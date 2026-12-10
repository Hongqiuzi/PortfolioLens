"""Train MiniLM on company-news triplets and evaluate all three rankers."""
import argparse
import hashlib
import json
import random
import time
from collections import defaultdict
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from scripts.benchmark import REVIEW_DATA_SHA256, REVIEW_PATH, evaluate, evaluate_articles, reviewed_pool, weak_pool
from scripts.dataset import COMPANIES, DEFAULT_DATA, DEFAULT_SEED, ROOT, grouped_split, load_documents, query_text

from scripts.rank import lexical_scores

DEFAULT_CHECKPOINT = ROOT / 'models/portfolio-minilm.safetensors'


def score_queries(documents, encoder=None):
    texts = [doc.text for doc in documents]
    queries = [company.query for company in COMPANIES]
    if encoder is None:
        similarities = [lexical_scores(query, texts) for query in queries]
    else:
        query_vectors = encoder.embeddings(queries)
        text_vectors = encoder.embeddings(texts)
        similarities = query_vectors @ text_vectors.T
    return {
        company.key: {doc.id: float(score) for doc, score in zip(documents, row)}
        for company, row in zip(COMPANIES, similarities)
    }


def triplets(documents, seed):
    rng = random.Random(seed)
    docs_by_company = defaultdict(set)
    for doc in documents:
        for key in doc.labels:
            docs_by_company[key].add(doc.group)
    matrix = TfidfVectorizer(ngram_range=(1, 2)).fit_transform([doc.text for doc in documents])
    topical_similarity = cosine_similarity(matrix)
    output = []
    for i, doc in enumerate(documents):
        for key in sorted(doc.labels):
            eligible = [j for j, candidate in enumerate(documents) if candidate.group not in docs_by_company[key]]
            if not eligible:
                continue
            hard = max(eligible, key=lambda j: topical_similarity[i, j])
            random_negative = rng.choice([j for j in eligible if j != hard] or [hard])
            for j in (hard, random_negative):
                output.append((query_text(key), doc.text, documents[j].text))
    return output


def train(encoder, documents, validation, checkpoint, epochs, seed, batch_size):
    import torch
    from torch.nn.functional import softplus

    encoder.enable_fine_tuning()
    optimizer = torch.optim.AdamW(
        [weight for weight in encoder.model.parameters() if weight.requires_grad], lr=2e-5
    )
    examples = triplets(documents, seed)
    rng = random.Random(seed)
    validation_pool = weak_pool(validation)
    best = None
    history = []
    for epoch in range(1, epochs + 1):
        rng.shuffle(examples)
        encoder.model.train()
        total_loss = 0
        for start in range(0, len(examples), batch_size):
            batch = examples[start:start + batch_size]
            queries, positives, negatives = (list(values) for values in zip(*batch))
            query, positive, negative = encoder(queries + positives + negatives).chunk(3)
            margin = (query * (positive - negative)).sum(dim=1)
            loss = softplus(-margin * 10).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(encoder.model.parameters(), max_norm=1)
            optimizer.step()
            total_loss += loss.item() * len(batch)
        encoder.model.eval()
        score = evaluate(validation_pool, score_queries(validation, encoder))['macro']['ndcg']
        if score is None:
            raise ValueError('The validation split has no relevance labels.')
        metrics = {'epoch': epoch, 'pairwise_loss': total_loss / len(examples), 'validation_ndcg_at_5': score}
        if best is None or score > best['validation_ndcg_at_5']:
            encoder.save_fine_tuning(checkpoint)
            best = metrics
        history.append(metrics)
        print(json.dumps(metrics), flush=True)
    encoder.load_fine_tuning(checkpoint)
    return {'triplets': len(examples), 'best_epoch': best['epoch'], 'epochs': history}


def validate_default_review(csv, seed, review):
    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
    if review and review.resolve() == REVIEW_PATH and (seed != DEFAULT_SEED or digest != REVIEW_DATA_SHA256):
        raise ValueError('The published reviewed labels require the original FinER-ABSA CSV and seed 42. '
                         'Use --weak-only or pass a review file for your data and split.')
    return digest


def experiment(args):
    dataset_digest = validate_default_review(args.csv, args.seed, args.review)

    import torch

    from scripts.dataset import split_summary
    from scripts.encoder import MODEL_NAME, MODEL_REVISION, Encoder

    clock = time.monotonic()
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(args.threads)
    documents, count = load_documents(args.csv)
    splits = grouped_split(documents, args.seed)
    test = splits['test']
    pools = {'weak': weak_pool(test)}
    if args.review:
        pools['reviewed'] = reviewed_pool(args.review, test)

    scores = {'tfidf': score_queries(test)}
    encoder = Encoder(args.base_model, args.device)
    scores['pretrained_minilm'] = score_queries(test, encoder)
    training = train(encoder, splits['train'], splits['validation'], args.checkpoint,
                     args.epochs, args.seed, args.batch_size)
    scores['finetuned_minilm'] = score_queries(test, encoder)
    sentence_evaluation = {
        name: {model: evaluate(pool, model_scores) for model, model_scores in scores.items()}
        for name, pool in pools.items()
    }
    article_evaluation = {
        name: {model: evaluate_articles(pools[name], evaluation, test)
               for model, evaluation in methods.items()}
        for name, methods in sentence_evaluation.items()
    }
    results = {
        'source_records': count,
        'dataset_sha256': dataset_digest,
        'seed': args.seed,
        'encoder': {'name': MODEL_NAME, 'revision': MODEL_REVISION},
        'environment': {'torch': str(torch.__version__), 'device': args.device,
                        'threads': args.threads, 'batch_size': args.batch_size},
        'splits': split_summary(splits),
        'training': training,
        'evaluation': sentence_evaluation,
        'article_evaluation': article_evaluation,
        'elapsed_seconds': round(time.monotonic() - clock, 1),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    for name, models in results['evaluation'].items():
        print(name)
        for model, metrics in models.items():
            print(model, {k: round(v, 4) if v is not None else None for k, v in metrics['macro'].items()})
    print(f'Saved {args.output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=DEFAULT_DATA)
    parser.add_argument('--base-model', type=Path, help='Optional local copy of the pinned MiniLM checkpoint.')
    parser.add_argument('--checkpoint', type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument('--output', type=Path, default=ROOT / 'results/experiment.json')
    parser.add_argument('--review', type=Path, default=REVIEW_PATH)
    parser.add_argument('--weak-only', action='store_true', help='Skip fixed-seed review labels.')
    parser.add_argument('--epochs', type=int, default=4)
    parser.add_argument('--seed', type=int, default=DEFAULT_SEED)
    parser.add_argument('--batch-size', type=int, default=24)
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--device', default='cpu')
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.threads) < 1:
        parser.error('epochs, batch size and threads must be positive')
    if args.weak_only:
        args.review = None
    try:
        experiment(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()

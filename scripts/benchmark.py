"""Build relevance pools and calculate macro-averaged ranking metrics."""
import csv
import hashlib
import math
from collections import defaultdict
from pathlib import Path

from scripts.dataset import COMPANIES, ROOT, grouped_split, load_documents

REVIEW_PATH = ROOT / 'data/review_labels.csv'
REVIEW_DATA_SHA256 = '4a53e81690c6ce194143cf1d897339a247d2b28d550afe88bd8f379fb65c1bdc'


def weak_pool(documents):
    group_labels = defaultdict(set)
    for doc in documents:
        group_labels[doc.group].update(doc.labels)
    return {
        company.key: {
            doc.id: doc.labels.get(company.key, 'unrelated')
            for doc in documents
            if company.key in doc.labels or company.key not in group_labels[doc.group]
        }
        for company in COMPANIES
    }


def review_sample(documents, seed=42, size=10):
    pools = weak_pool(documents)
    for company in COMPANIES:
        labels = pools[company.key]
        positive = [doc for doc in documents if labels.get(doc.id) in {'explicit', 'implicit'}]
        negative = [doc for doc in documents if labels.get(doc.id) == 'unrelated']

        def order(doc):
            return hashlib.sha256(f'{seed}/{company.key}/{doc.id}'.encode()).hexdigest()

        peers = {other.key for other in COMPANIES if other.sector == company.sector and other != company}
        candidates = [doc for doc in negative if peers.intersection(doc.labels)]
        hard = sorted(candidates, key=order)[:max(0, (size - len(positive) + 1) // 2)]
        other = sorted((doc for doc in negative if doc not in hard), key=order)[:max(0, size - len(positive) - len(hard))]
        yield company.key, sorted(positive + hard + other, key=order)


def reviewed_pool(path, documents):
    known_ids = {doc.id for doc in documents}
    known_companies = {company.key for company in COMPANIES}
    judgments = defaultdict(dict)
    with Path(path).open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle):
            company, document, label = row['company'], row['document_id'], row['label']
            if company not in known_companies or document not in known_ids or document in judgments[company]:
                raise ValueError(f'Invalid or duplicate review key {company}/{document}.')
            if label not in {'explicit', 'implicit', 'unrelated', 'uncertain'}:
                raise ValueError(f'Unknown review label {label!r}.')
            judgments[company][document] = label
    return {company: {doc: label for doc, label in labels.items() if label != 'uncertain'}
            for company, labels in judgments.items()}


def evaluate(pools, all_scores, k=5):
    if k < 1:
        raise ValueError('k must be positive.')
    by_company = {}
    for company, labels in pools.items():
        if not labels:
            continue
        scores = all_scores[company]
        if any(not math.isfinite(scores[doc]) for doc in labels):
            raise ValueError(f'Non-finite score for {company}.')
        def rank_key(document):
            tie = hashlib.sha256(f'{company}/{document}'.encode()).digest()
            return -scores[document], tie

        ranked = sorted(labels, key=rank_key)
        top = ranked[:k]
        flags = [labels[doc] in {'explicit', 'implicit'} for doc in ranked]
        relevant, hits = sum(flags), sum(flags[:k])
        implicit = sum(label == 'implicit' for label in labels.values())
        implicit_hits = sum(labels[doc] == 'implicit' for doc in top)
        dcg = sum(flag / math.log2(i + 2) for i, flag in enumerate(flags[:k]))
        ideal = sum(1 / math.log2(i + 2) for i in range(min(k, relevant)))
        by_company[company] = {
            'candidates': len(ranked), 'positives': relevant, 'implicit_positives': implicit,
            'precision': hits / k,
            'recall': hits / relevant if relevant else None,
            'ndcg': dcg / ideal if ideal else None,
            'implicit_recall': implicit_hits / implicit if implicit else None,
            'screened_out': 1 - len(top) / len(ranked),
            'ranking': ranked,
        }
    macro = {}
    for key in ('precision', 'recall', 'ndcg', 'implicit_recall', 'screened_out'):
        values = [row[key] for row in by_company.values() if row[key] is not None]
        macro[key] = sum(values) / len(values) if values else None
    return {'k': k, 'query_count': len(by_company), 'pair_count': sum(len(x) for x in pools.values()),
            'macro': macro, 'by_company': by_company}


def evaluate_articles(pools, sentence_results, documents):
    """Collapse ranked sentences to one result per source article group."""
    group_ids = {}
    group_by_sentence = {}
    for doc in sorted(documents, key=lambda doc: doc.id):
        group_by_sentence[doc.id] = group_ids.setdefault(doc.group, doc.id)

    article_labels = {}
    article_scores = {}
    for company, result in sentence_results['by_company'].items():
        labels = {}
        scores = {}
        for position, sentence in enumerate(result['ranking']):
            group = group_by_sentence[sentence]
            label = pools[company][sentence]
            old = labels.setdefault(group, label)
            if label == 'explicit' or (label == 'implicit' and old == 'unrelated'):
                labels[group] = label
            scores.setdefault(group, -position)
        article_labels[company] = labels
        article_scores[company] = scores
    return evaluate(article_labels, article_scores, k=sentence_results['k'])


if __name__ == '__main__':
    import argparse
    from scripts.dataset import DEFAULT_DATA, DEFAULT_SEED

    parser = argparse.ArgumentParser(description='Print a deterministic test pool for relevance review.')
    parser.add_argument('--csv', type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    documents, _ = load_documents(args.csv)
    for company, docs in review_sample(grouped_split(documents, DEFAULT_SEED)['test']):
        print(f'\n{company}')
        for doc in docs:
            print(f'{doc.id}\t{doc.text}\t{doc.url.split("/")[-1]}')

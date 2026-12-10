"""Load FinER-ABSA and keep duplicate sentences and source articles together."""
import argparse
import csv
import json
import random
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / 'data/raw/finer.csv'
DEFAULT_SEED = 42


@dataclass(frozen=True)
class Company:
    key: str
    query: str
    names: tuple[str, ...]
    sector: str
    tickers: tuple[str, ...]


COMPANIES = (
    Company('toyota', 'Toyota Toyota Motor Corporation TM', ('Toyota', 'Toyota Motor Corp'), 'auto', ('TM', '7203', '7203.T')),
    Company('gm', 'General Motors GM', ('General Motors Co', 'General Motors'), 'auto', ('GM',)),
    Company('tesla', 'Tesla Tesla Inc TSLA', ('Tesla Inc', 'Tesla'), 'auto', ('TSLA',)),
    Company('volkswagen', 'Volkswagen Volkswagen Group VW', ('Volkswagen Group', 'Volkswagen'), 'auto', ('VW', 'VOW3', 'VOW3.DE')),
    Company('apple', 'Apple Apple Inc AAPL', ('Apple Inc',), 'technology', ('AAPL',)),
    Company('nvidia', 'Nvidia Nvidia Corp NVDA', ('Nvidia Corp',), 'technology', ('NVDA',)),
)


@dataclass(frozen=True)
class Document:
    id: str
    text: str
    url: str
    group: str
    labels: dict[str, str]


def normalize(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def expand_company_query(value):
    key = normalize(value).removeprefix('$')
    for company in COMPANIES:
        aliases = (company.key, *company.names, *company.tickers)
        if key in {normalize(alias) for alias in aliases}:
            return company.query
    return value


def normalized_url(value):
    url = urlsplit(value.strip())
    if url.scheme not in {'http', 'https'} or not url.netloc:
        return ''
    return urlunsplit(('https', url.netloc.lower(), url.path.rstrip('/'), '', ''))


def load_documents(path):
    names = {normalize(name): company.key for company in COMPANIES for name in company.names}
    parents = {}

    def root(item):
        while parents[item] != item:
            item = parents[item]
        return item

    by_text = defaultdict(list)
    source_rows = 0
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        required = {'SID', 'Sentence', 'URL', 'Entity', 'Entity Type'}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError('CSV is missing required FinER-ABSA columns.')
        for row in reader:
            source_rows += 1
            text = normalize(row['Sentence'])
            url = normalized_url(row['URL'])
            kind = row['Entity Type'].strip().lower()
            if not text or not url or kind not in {'explicit', 'implicit'}:
                continue
            parents.setdefault(url, url)
            if by_text[text]:
                previous = root(by_text[text][0][0])
                parents[root(url)] = previous
            entity = normalize(row['Entity'])
            by_text[text].append((url, row['SID'], row['Sentence'].strip(), names.get(entity, entity), kind))

    documents = []
    for entries in by_text.values():
        url, sid, text, _, _ = entries[0]
        labels = {}
        for _, _, _, key, kind in entries:
            if kind == 'explicit' or key not in labels:
                labels[key] = kind
        documents.append(Document(sid, text, url, root(url), labels))
    return sorted(documents, key=lambda document: document.id), source_rows


def grouped_split(documents, seed=DEFAULT_SEED):
    """Prefer partitions with both label kinds and multiple firms on holdout."""
    groups = defaultdict(list)
    group_labels = defaultdict(set)
    for document in documents:
        groups[document.group].append(document)
        group_labels[document.group].update(document.labels.items())
    keys = sorted(groups)
    if len(keys) < 5:
        raise ValueError('At least five distinct article groups are required.')
    valid_size = max(1, round(len(keys) * 0.15))
    test_size = max(1, round(len(keys) * 0.20))
    generator = random.Random(seed)
    best_score = -1
    for _ in range(400):
        order = generator.sample(keys, len(keys))
        split = [order[valid_size + test_size:], order[:valid_size], order[valid_size:valid_size + test_size]]
        evidence = [Counter(pair for group in part for pair in group_labels[group]) for part in split]
        train, valid, test = evidence
        score = sum(
            3 * int(test[(company.key, 'implicit')] > 0)
            + 2 * int(test[(company.key, 'explicit')] > 0)
            + 2 * int(valid[(company.key, 'implicit')] + valid[(company.key, 'explicit')] > 0)
            + 2 * int(train[(company.key, 'implicit')] + train[(company.key, 'explicit')] >= 2)
            for company in COMPANIES
        )
        if score > best_score:
            chosen, best_score = split, score
    return {
        name: sorted((doc for group in part for doc in groups[group]), key=lambda doc: doc.id)
        for name, part in zip(('train', 'validation', 'test'), chosen)
    }


def query_text(key):
    for company in COMPANIES:
        if company.key == key:
            return company.query
    return key


def split_summary(splits):
    return {
        name: {
            'documents': len(docs),
            'article_groups': len({doc.group for doc in docs}),
            'queries': {
                company.key: dict(Counter(doc.labels[company.key] for doc in docs if company.key in doc.labels))
                for company in COMPANIES
            },
        }
        for name, docs in splits.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=DEFAULT_DATA)
    parser.add_argument('--seed', type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    documents, original = load_documents(args.csv)
    print(json.dumps({'source_records': original, 'usable_sentences': len(documents),
                      'split': split_summary(grouped_split(documents, args.seed))}, indent=2))


if __name__ == '__main__':
    main()

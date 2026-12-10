"""Download the original data on demand and report its structure."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from urllib.request import urlretrieve

URL = 'https://raw.githubusercontent.com/JAIST-KnOWLab/FinER-ABSA/01144d3d3ebdd8c5ab71369f8bcb86d0f7a54ff7/FINER-ABSA%20Dataset_sample.csv'
ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {'SID', 'Sentence', 'URL', 'Entity', 'Ticker', 'Entity Type'}


def audit(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        columns = set(reader.fieldnames or [])
        if missing := REQUIRED - columns:
            raise ValueError(f'Missing columns: {sorted(missing)}')
        rows = list(reader)
    nonempty = lambda key: [str(r.get(key) or '').strip() for r in rows if str(r.get(key) or '').strip()]
    return {'rows': len(rows), 'entity_types': dict(Counter(nonempty('Entity Type'))),
            'unique_entities': len(set(nonempty('Entity'))), 'unique_urls': len(set(nonempty('URL'))),
            'missing_sentence': len(rows)-len(nonempty('Sentence')),
            'missing_entity': len(rows)-len(nonempty('Entity')),
            'duplicate_sentence_rows': len(nonempty('Sentence'))-len(set(s.casefold() for s in nonempty('Sentence')))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--csv', type=Path, default=ROOT/'data/raw/finer.csv')
    p.add_argument('--download', action='store_true')
    args = p.parse_args()
    if args.download and not args.csv.exists():
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.csv.with_suffix('.part')
        try:
            urlretrieve(URL, tmp)
            audit(tmp)  # do not publish a corrupt download
            tmp.replace(args.csv)
        finally:
            tmp.unlink(missing_ok=True)
    if not args.csv.exists():
        p.error('No local dataset. Use --download or supply --csv.')
    print(json.dumps(audit(args.csv), indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()

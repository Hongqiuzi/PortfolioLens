"""Audit the published English ranking without rerunning any training."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from scripts.dataset import DEFAULT_DATA, ROOT


def diagnostics(results, csv_path):
    score_deltas = {}
    ceilings = {}
    for unit, key in [('sentence', 'evaluation'), ('article', 'article_evaluation')]:
        for name, comparison in results[key].items():
            base = comparison['pretrained_minilm']
            tuned = comparison['finetuned_minilm']
            by_company = base['by_company']
            positive = sum(row['positives'] for row in by_company.values())
            k = base['k']
            seats = k * len(by_company)
            best = sum(min(k, row['positives']) for row in by_company.values())
            ceilings[f'{unit}_{name}'] = {
                'labeled_relevant': positive, 'fixed_slots': seats,
                'max_precision': best / seats if seats else None,
            }
            if unit == 'sentence':
                delta = {
                    firm: tuned['by_company'][firm]['ndcg'] - row['ndcg']
                    for firm, row in by_company.items()
                    if row['ndcg'] is not None and tuned['by_company'][firm]['ndcg'] is not None
                }
                without_gm = [value for firm, value in delta.items() if firm != 'gm']
                score_deltas[name] = {
                    'ndcg_at_5_delta_by_company': delta,
                    'mean_delta': sum(delta.values()) / len(delta) if delta else None,
                    'mean_delta_without_gm': sum(without_gm) / len(without_gm) if without_gm else None,
                }
    data = {'published_results': score_deltas, 'fixed_budget_ceiling': ceilings}
    if csv_path and csv_path.is_file():
        import hashlib

        digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        if digest != results['dataset_sha256']:
            raise ValueError('Data audit requires the CSV pinned in the published results.')
        all_rows, traceable = Counter(), Counter()
        with csv_path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                kind = row['Entity Type'].strip().lower()
                if kind not in {'explicit', 'implicit'}:
                    continue
                all_rows[kind] += 1
                if row['URL'].strip():
                    traceable[kind] += 1
        data['source_subset'] = {
            'all_labeled': dict(all_rows), 'labeled_with_url': dict(traceable),
            'implicit_share_all_labeled': all_rows['implicit'] / all_rows.total(),
            'implicit_share_labeled_with_url': traceable['implicit'] / traceable.total(),
        }
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=ROOT / 'docs/results.json')
    parser.add_argument('--csv', type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    print(json.dumps(diagnostics(json.loads(args.results.read_text(encoding='utf-8')), args.csv), indent=2))


if __name__ == '__main__':
    main()

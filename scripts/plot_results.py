"""Render the benchmark comparison directly from an experiment result."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')

import matplotlib.pyplot as plt
import numpy as np

from scripts.dataset import ROOT

METHODS = (
    ('tfidf', 'TF-IDF', '#65768a'),
    ('pretrained_minilm', 'Pretrained MiniLM', '#298ea1'),
    ('finetuned_minilm', 'Fine-tuned MiniLM', '#096557'),
)
METRICS = (
    ('precision', 'Precision@5'),
    ('recall', 'Recall@5'),
    ('ndcg', 'nDCG@5'),
    ('implicit_recall', 'Implicit\nRecall@5'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'results/experiment.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/benchmark.svg')
    args = parser.parse_args()
    results = json.loads(args.input.read_text(encoding='utf-8'))['evaluation']
    matplotlib.rcParams.update({
        'svg.fonttype': 'none', 'svg.hashsalt': 'portfoliolens',
        'font.family': 'DejaVu Sans', 'text.color': '#162c42',
    })
    figure, axes = plt.subplots(1, len(results), figsize=(5.5 * len(results), 4.3), sharey=True,
                                squeeze=False, layout='constrained')
    x = np.arange(len(METRICS))
    for axis, (pool, runs) in zip(axes[0], results.items()):
        first = runs['tfidf']
        label = 'Broad test pool' if pool == 'weak' else 'Reviewed test pool'
        axis.set_title(f"{label} · {first['pair_count']} pairs", loc='left', fontsize=12, fontweight='bold')
        for i, (method, name, color) in enumerate(METHODS):
            values = [runs[method]['macro'][metric] for metric, _ in METRICS]
            bars = axis.bar(x + 0.24 * (i - 1), [value or 0 for value in values],
                            width=0.22, label=name, color=color)
            axis.bar_label(bars, labels=[f'{value:.2f}' if value is not None else '' for value in values],
                           padding=3, fontsize=7)
        axis.set_xticks(x, [label for _, label in METRICS], fontsize=9)
        axis.set_ylim(0, 1.15)
        axis.set_yticks(np.arange(0, 1.01, 0.25))
        axis.grid(axis='y', color='#dbe4ed', linewidth=0.7)
        axis.set_axisbelow(True)
        for edge in ('top', 'right', 'left'):
            axis.spines[edge].set_visible(False)
    figure.suptitle('Company news relevance ranking', x=0.01, ha='left', fontsize=16, fontweight='bold')
    handles, labels = axes[0][0].get_legend_handles_labels()
    figure.legend(handles, labels, loc='outside lower center', ncol=3, frameon=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.output, metadata={'Date': None})
    if args.output.suffix.lower() == '.svg':
        svg = args.output.read_text(encoding='utf-8')
        args.output.write_text('\n'.join(line.rstrip() for line in svg.splitlines()) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

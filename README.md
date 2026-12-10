# PortfolioLens

Individual deep learning course project: financial news relevance ranking.

**Question:** Can a small Transformer fine-tuned on financial text rank company-relevant news better than TF-IDF and the same pretrained model?

**Scope:** Company-specific news ranking and optional filtering. No stock forecasts, sentiment analysis, trading, portfolio balances, live feeds, or full agent. The first dataset candidate is English-language FinER-ABSA (Reuters sentence-level company annotations, global listed companies). Market scope follows data availability.

## Quick start

Python 3.10–3.12 recommended. Install `uv` from https://docs.astral.sh/uv/ if needed.

```bash
uv sync
uv run python -m unittest discover -s tests -v
uv run python scripts/rank.py --company 'Apple iPhone consumer electronics' --csv data/demo.csv
uv run python scripts/audit.py --download
```

The demo uses explicitly synthetic examples, not research evidence. The download retrieves the original CSV from the authors' repository and keeps it local. You can also download it manually to `data/raw/finer.csv` and run `uv run python scripts/audit.py`. No raw third-party articles are committed. The audit reports actual data structure, not model accuracy.

## Research plan

1. Inspect and validate the data; construct company/news pairs from original entity labels, with carefully sampled weak negatives. Audit labels manually, including ambiguous and implicit examples.
2. Split by source article before generating pairs, remove duplicate text across splits, and manually review a small independent ranking test set.
3. Compare TF-IDF, a lightweight pretrained Transformer, and the same Transformer after PyTorch fine-tuning. Use continuous scores for ranking; use a validation-set threshold for optional filtering.
4. Evaluate Precision@10, Recall@10 and optionally nDCG@10 if graded labels are available. Report F1 and filtering rate with a validation-selected threshold. Distinguish weak labels from manually reviewed ground truth.
5. Build a small web interface; document reproducible commands, results, limitations, and genuine coding-agent experience.

## Status

Initial scope and data audit tooling only. TF-IDF demo is a functional smoke test, not a benchmark. No trained Transformer or validated performance results yet.

See `docs/proposal.md`, `docs/data.md`, and `docs/development-log.md`.

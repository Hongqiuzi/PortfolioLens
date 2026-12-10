# Development log

## 2026-12-07 — Scope and dataset investigation

- Student chose a narrow news ranking problem, existing data first, and one fine-tuned model rather than a complete portfolio agent.
- AI assistant compared EFSA, FNSPID and FinER-ABSA. GitHub connector returned the original FinER-ABSA CSV text (296,564 characters) and actual column header; sample rows confirmed company names, text and implicit/explicit labels.
- GitHub account Hongqiuzi verified; connector supports commits to existing repositories but no create-repository action. Local Git repository initialized as a fallback.
- Container download attempt failed with DNS/network error. Local real-data parsing and pretrained model download remain unverified. No experiment results claimed.
- Student review pending: inspect proposal and data labeling assumptions. This log records actual assistance, not invented personal reflections.

## 2026-12-07 — Starter baseline and full connector CSV audit

- Parsed the complete CSV returned by the GitHub connector using a quote-aware CSV parser: 1,005 rows, zero malformed rows, 785 Explicit, 215 Implicit, 5 None; 431 distinct nonempty entity strings, 191 distinct nonempty URL strings, 1,003 distinct case-insensitive trimmed sentences. These are raw string counts, not cleaned or validated labels. The small number of URLs reinforces article-grouped splitting.
- Implemented a Python dataset audit script and TF-IDF ranking CLI. Added three unit tests covering ranking, input validation and CSV auditing; all passed in the working environment. Synthetic demo ranked the explicitly matching Apple headline first (0.160 cosine similarity); the other three scored zero, illustrating lexical matching's limits without establishing performance on real data.
- `uv sync`, local real-data download, and Transformer training were not tested because this environment has no network access and lacks Transformer dependencies. No model comparison or final metrics yet.

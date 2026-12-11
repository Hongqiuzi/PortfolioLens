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

## Experiment and demo implementation

- Imported the verified starter tree onto the existing GitHub history. Ran the starter tests and confirmed the fetched data file matches the authors' Git blob.
- Found 744 missing URLs and a ticker collision between Tesla and Stellantis. Kept source-verifiable rows for the grouped split and used explicit company-name mappings for benchmark queries.
- Sampled and reviewed 62 held-out query–sentence pairs before looking at the final model rankings. Logged the company labels and rationale by source row ID.
- Ran four PyTorch epochs on CPU and used validation nDCG@5 to select the checkpoint. Repeated the run after replacing source-row tie ordering with a deterministic company–ID hash. The tie fix changed the TF-IDF reviewed score. The final output records the corrected benchmark.
- Built the local CSV review workflow and saved a chart and machine-readable rankings generated from the run.

## Regression audit

- Reproduced missing ticker-only matches, zero-score entries in the queue, CSV errors from bad source URLs, and outdated results after input changed. Added browser checks for late responses, source-link recovery and export.
- Confirmed zero overlap in source groups and normalized duplicate sentences across the original partitions. Added a corpus hash check for the bundled reviewed labels and fixed the Precision@5 denominator for short lists.
- Reran all four epochs and verified the original sentence-level model rankings and metrics. Added a source-article diagnostic to show the effect of multiple relevant excerpts from the same article.

## China AI watchlist

- The student clarified that opening the product should pull a China-first AI brief, including AIoT and Hikvision, with market relevance as the selection criterion.
- Added live Chinese search and publisher feeds, headline date and source-health checks, duplicate removal, and event-level relevance notes. Tenders for general compute infrastructure and minor Hikvision purchases were reviewed as examples of noise.
- Used a pinned Chinese BGE encoder to compare headlines with market-relevant event descriptions and background-news descriptions. The original MiniLM ranking benchmark remains the controlled course experiment. The live product ranks reading priority using headlines and is not a market-return backtest.

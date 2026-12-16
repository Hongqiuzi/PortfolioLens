# PortfolioLens experiment results

## Question

Can a small pretrained Transformer improve a five-item review queue, especially when a financial news excerpt refers to the monitored company indirectly? This experiment compared TF-IDF, pretrained MiniLM, and the same MiniLM with its last two layers fine-tuned.

![Benchmark metrics for the two held-out test pools](benchmark.svg)

| Test pool | Model | Precision@5 | Recall@5 | nDCG@5 | Implicit recall@5 |
| --- | --- | ---: | ---: | ---: | ---: |
| Broad, 269 pairs | TF-IDF | .267 | .417 | .473 | .100 |
| Broad, 269 pairs | Pretrained MiniLM | .400 | .917 | .801 | .800 |
| Broad, 269 pairs | Fine-tuned MiniLM | .433 | 1.000 | .878 | 1.000 |
| Reviewed, 62 pairs | TF-IDF | .333 | .667 | .547 | .500 |
| Reviewed, 62 pairs | Pretrained MiniLM | .433 | 1.000 | .917 | 1.000 |
| Reviewed, 62 pairs | Fine-tuned MiniLM | .433 | 1.000 | .903 | 1.000 |

Scores are macro-averaged across the six company queries. Implicit recall averages the five companies with at least one relevant implicit example. See the [run output with per-company rankings](results.json).

## What changed in the queue

- The broad test pool has 13 annotated relevant company–sentence pairs. Pretrained MiniLM put 12 of those in the top five per company. Fine-tuning added the implicit GM example `S0141`, which ranked fifth for GM. The source establishes the company, while the excerpt only gives a description.
- On the reviewed pool, both MiniLM models found all 13 relevant pairs within the first five per company. Fine-tuning moved a relevant Volkswagen example from second to third in the broad pool and switched two unrelated EV items at the head of Tesla's reviewed queue. The Tesla example associated with the Shanghai Model 3 factory `S0134` was third for both MiniLM models in the reviewed pool. TF-IDF promoted an incidental Tesla reference in Nvidia's stock-split news `S0205`.
- Reviewing a fixed five results for each company means inspecting 30 pairs out of 269 in the broad evaluation. That defers 239 pairs, about 89% of the reading queue. This is a review budget. The measured recall is conditional on this particular candidate pool and its labels.

## Sensitivity to the company mix

On the broad pool, fine-tuning raised GM's nDCG@5 by .544, reduced Volkswagen's by .080, and left the other four unchanged. With GM omitted as a sensitivity check, not as a revised test set, the mean change is −.016 instead of +.077. The only new top-five hit entered at rank five. This is evidence of a useful example, not a stable fine-tuning lift across firms.

Recalculate this diagnostic and the fixed-budget ceilings without running training: `python -m scripts.diagnose_english` (the dataset selection audit is included when the pinned CSV has been downloaded).

## Reading by source article

The rerun also deduplicates the rankings by source article group. Both pools have nine relevant company–article pairs. The broader pool has 228 total pairs and the reviewed pool has 54.

| Model | Broad Precision@5 | Broad Recall@5 | Reviewed Precision@5 | Reviewed Recall@5 |
| --- | ---: | ---: | ---: | ---: |
| TF-IDF | .133 | .417 | .200 | .667 |
| Pretrained MiniLM | .267 | .917 | .300 | 1.000 |
| Fine-tuned MiniLM | .300 | 1.000 | .300 | 1.000 |

The fine-tuned model retrieved nine relevant company–article pairs among the 30 slots in each pool. Sentence-level Precision@5 was .433 because multiple relevant sentences can come from one article. Both MiniLM variants recovered all nine article-level positives in the reviewed pool, so .300 is the highest possible Precision@5 there at six times five fixed slots. The lower article-level precision reflects a different unit and positive count, not a measured decline in ranking quality. The article-level diagnostic groups the scored excerpts. The benchmark uses a fixed review budget, while the demo's TF-IDF queue omits items with zero keyword overlap.

## Why the lexical comparison needs care

In the broad pool, **254 of 269** company–sentence pairs have zero TF-IDF cosine similarity. The fixed five-slot benchmark resolves ties by a deterministic hash, so **17 of 30** top-five slots have a score of zero. For Toyota, every candidate ties at zero. By contrast, the interactive TF-IDF demo omits zero-score items. The difference between MiniLM and this baseline therefore reflects a weakness of exact term matching in this particular sample; it does not show that MiniLM would beat every lexical retrieval system.

To reproduce those counts from the project root after the [pinned dataset download and locked setup](../README.md#reproduce-the-experiment), run this block in a Python session in the project environment:

```python
import hashlib
import json

from scripts.dataset import COMPANIES, DEFAULT_DATA, ROOT, grouped_split, load_documents
from scripts.rank import lexical_scores

run = json.loads((ROOT / "docs/results.json").read_text(encoding="utf-8"))
assert hashlib.sha256(DEFAULT_DATA.read_bytes()).hexdigest() == run["dataset_sha256"]
documents, _ = load_documents(DEFAULT_DATA)
test = grouped_split(documents, run["seed"])["test"]
bench = run["evaluation"]["weak"]["tfidf"]
total = slots = 0
for company in COMPANIES:
    scores = lexical_scores(company.query, [doc.text for doc in test])
    by_id = dict(zip((doc.id for doc in test), scores))
    ranked = bench["by_company"][company.key]["ranking"]
    zeros = sum(by_id[sid] == 0 for sid in ranked)
    top_zeros = sum(by_id[sid] == 0 for sid in ranked[:bench["k"]])
    print(company.key, zeros, len(ranked), top_zeros)
    total += zeros
    slots += top_zeros
print(total, slots)  # 254 17
```

## Training and limits

The 261 rows with traceable sources split into 179 training, 37 validation, and 45 held-out sentences. Training produced 358 triplets. Over four epochs the training loss fell from .323 to .166. Validation nDCG@5 reached .512 at epoch three, which was the selected checkpoint.

The reviewed set was adjudicated by Codex in one pass and has six target companies, 13 relevant pairs and nine distinct positive article groups. Five Nvidia positives come from one article. The broad set uses weak negatives, and the two evaluations share test articles. This is one held-out split. Repeated sentences from one article, missing positive labels, and a changed news mix can alter the ranking comparison. The pinned sample CSV supplies a source URL for 261 rows. Restricting this run to those rows trades coverage for verifiable article-level grouping. In the pinned CSV, 215 of 1,000 labeled rows are implicit (21.5%); the share rises to 176 of 261 (67.4%) after requiring a source URL. This makes the surviving set a useful implicit-reference stress test rather than a representative sample of a general financial news feed.

For the full writeup, the student should add their own assessment of the coding workflow and the cases they reviewed. The [development log](development-log.md) records the observed work and debugging steps.

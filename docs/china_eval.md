# China AI event ranking pilot

This pilot asks two separate questions: how many important events make it through the current headline screen, and does BGE improve the order of those that survive? It replays [34 sourced events](../data/china_eval_events.csv) across December 5, 10, and 14, 2026, using the [curation and label protocol](china_eval_data.md). Headlines are normalized paraphrases. These are retrospective editorial snapshots, not captured RSS, a human gold standard, or a market-return test. Examples hard-coded during app development are excluded.

## Result

| Ranker on the same screened events | Precision@5 | Whole-pool nDCG@5 | nDCG@5 conditional on nonempty screened pool |
| --- | ---: | ---: | ---: |
| Publication recency | .267 | .400 | .868 |
| Fixed rules | .267 | .460 | 1.000 |
| Same rules + BGE | .267 | .406 | .880 |
| Same rules + BGE + old semantic cutoff | .267 | .406 | .880 |

The screen kept **8/34** candidates, including **4/15** events judged important and **1/3** judged as challenging a specified thesis. It kept **4, 4, and 0** events across the three dates. The five-item precision is therefore four important events out of 15 fixed slots across the experiment, and is identical across rankers because fewer than five events survived each date and the semantic cutoff removed none. The conditional nDCG is only over the two nonempty days; it describes ordering against the best order of the surviving candidates, not discovery performance.

**Product decision:** lightweight rules are the default. In this small replay, BGE did not add top-five hits and downgraded the order relative to the same rules without the semantic term. BGE remains an opt-in demonstration and comparison, not a claimed loss on all news streams. The practical bottleneck is upstream: exact wording and channel terms reject important events before any model sees them. For example, paraphrases about metered API availability or a regulatory proposal can miss the current cues. Improve source- or metadata-assisted recall on a development set, then score on genuinely new, unmodified dated snapshots with more than five eligible events on multiple days. Do not tune on this set and call the rerun independent.

## Reproduce

```bash
uv run --locked --extra experiment python -m scripts.china_eval --require-bge --output results/china_eval.json
```

The runner records the data and code hashes, fixed Chinese BGE model revision, package versions, all selected events, and all important events rejected by the screen. The [published JSON](china_eval_results.json) was reproduced byte for byte in a separate run. Use `--rules-only` to evaluate the two non-neural arms without BGE. This experiment holds candidate and scoring conditions fixed; it does not test live retrieval, headline clustering, daily display quotas, investment returns, or editorial agreement.

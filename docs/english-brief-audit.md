# English Market Brief: a blind replay of the headline screen

**The tested release missed important events before it got to ranking.** In this small closed replay the sector view showed **3 of 10** grade-2 events; the NVDA company view showed **1 of 6**. Every grade-2 miss occurred at the title screen. No date had five candidates after screening in either view.

## What was tested

Thirty English headlines (26 grouped events) were curated and checked against public sources for December 10, 11 and 14, 2026, Eastern time. The primary grade is for the **AI chips** sector; the secondary grade is for **NVDA** specifically. The same input titles were provided independently to both watches, so they are not six independent days. Grade 2 means worth checking within a five-event reading budget; grade 1 means background or tentative; grade 0 means off-topic, commentary, or no qualifying new event. Rewrites of one publication event share one event key, and later mentions of the same event do not earn more credit.

A source-checking agent froze its grades without seeing app outputs. A separate agent received only IDs, titles, publishers, public URLs and publication times, with no event keys, grades, or rationales. It froze the results of release `5cd3483a93fdece96102c83f54b767d3f5afc9a2` before matching to the labels. The [input rows](../data/english_brief_audit/inputs.jsonl), [source rationales](../data/english_brief_audit/labels.jsonl), [frozen rankings](../data/english_brief_audit/rankings.json), and [scores](../data/english_brief_audit/scores.json) record the audit.

This manually supplied pool tests the production headline gate, deduplication and display, not whether the original feeds would retrieve each story. Each replay is limited to one Eastern calendar day, with no history or direct-publisher bonus. All timestamps in this pool had minute or second precision. The release postdates the sampled dates, and titles reflect the retrieved versions of the articles. This is a retrospective challenge with agent labels, not a live feed recall estimate, a prospective holdout, or a study of price moves. A separate live smoke check confirmed that the feeds returned results, not whether those results were accurate.

## Results from the primary grades

| Eastern date | AI chips: grade-2 shown / reference | NVDA: grade-2 shown / reference | All cards shown: AI chips / NVDA |
| --- | ---: | ---: | ---: |
| Dec 10 | 2 / 3 | 1 / 2 | 2 / 1 |
| Dec 11 | 0 / 2 | 0 / 1 | 1 / 1 |
| Dec 14 | 1 / 5 | 0 / 3 | 1 / 0 |
| **Total** | **3 / 10** | **1 / 6** | **4 / 2** |

The headline gate kept 4 of 30 input titles in AI chips and 2 of 30 in NVDA. All kept titles were displayed. The gate requires both a watch term and a recognized event or risk cue. Six of seven missed sector events and all five missed NVDA events lacked a recognized event cue in every supplied title. Two missed NVDA events did contain a company-name match, so broadening aliases alone would not solve this. Fixed-slot Precision@5 was 3/15 (.200) and 1/15 (.067), respectively. These denominators include unused slots and are not percentages of the rendered cards judged correct. Mean nDCG@5 by day was .393 and .234. Newest-first on the *same screened and deduplicated candidates* had identical scores for both views. Newest-first on the *unscreened supplied pool* found 4/10 and 2/6 important events, respectively, but also put three grade-0 titles into each fifteen-slot queue. The latter changes both filtering and ordering, so it does not isolate a benefit from using chronology.

### Sensitivity to a second labeler

A second agent graded the same unlabelled inputs without seeing the first labels or the ranking. They independently grouped all 30 headlines into the same 26 events. The exact three-grade agreement was 21/26 for AI chips and 22/26 for NVDA; the two agreed on whether a story was grade 2 for 23/26 and 25/26 events, respectively. With the second labels, each watch surfaced **1 of 7** grade-2 events. The set of misses depends on the relevance judgment, but the headline gate was still the bottleneck. These are two agent judgments, not independent human validation. See the [second labels](../data/english_brief_audit/second_labels.jsonl) and [event-level agreement](../data/english_brief_audit/label_agreement.json). To score this second pass, use the command below with `--gold data/english_brief_audit/second_labels.jsonl` and omit `--check`.

### What the rules missed

- The [signed Dorothy 3 lease](https://www.solunacomputing.com/news/soluna-and-applied-digital-dorothy-3-joint-venture/) is a material infrastructure commitment in this watch. Its title names the operators rather than the chipmaker; the issuer describes anticipated NVIDIA systems. It is not a GPU purchase order. Neither watch retained the matched source titles.
- The [Exascale announcement](https://www.globenewswire.com/news-release/2026/12/14/3420698/0/en/exascale-announces-approximately-59-million-in-three-year-gpu-compute-agreements-with-fluxion-ai.html) names B300 units in the story, not NVIDIA in the headline. Neither watch retained it. The approximately $59 million is for compute services and includes an older agreement; it is not revenue booked by NVIDIA.
- The supplied [ChronoScale announcement](https://www.globenewswire.com/news-release/2026/12/14/3420785/0/en/chronoscale-begins-generating-revenue-from-first-4-000-gpus-at-odessa-ai-infrastructure-campus.html) about revenue from deployed GPUs did surface in AI chips. It was relevant at sector level, but the announcement did not identify the chip supplier, so it did not justify a grade-2 NVDA signal.

**Priority for a new version:** broaden the evidence available to the intake screen, such as short source summaries with attributed suppliers and event-stage terms, and preserve source context. Then test once on new dates with both useful and distracting candidates. This replay did not tune production rules or establish that an encoder would improve live decisions.

## Reproduce without a model download

From the repository root, run these with Python 3.12:

```bash
python -m scripts.replay_english_brief data/english_brief_audit/inputs.jsonl --check data/english_brief_audit/rankings.json
python -m scripts.score_english_replay --gold data/english_brief_audit/labels.jsonl --inputs data/english_brief_audit/inputs.jsonl --rankings data/english_brief_audit/rankings.json --check data/english_brief_audit/scores.json
```

The evaluation scripts do not query the network or load trained weights. The replay checks the frozen app source hashes. Per-day scores, fixed-slot metrics and source-level trace are in the checked JSON; labels and scores are not used by the local product.

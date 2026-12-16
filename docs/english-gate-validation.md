# Screening AI chip news: before and after

## Separate dates: December 7, 8 and 9, 2026

| Watch | Inputs used | Priority at screen | Priority shown | Noise: screen / shown | Cards / 15 | Repeat slots | Days below 5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AI chips | Original title | 4/10 | 4/10 | 1 / 1 | 6 | 0 | 2 |
| AI chips | New title | 5/10 | 5/10 | 1 / 1 | 7 | 0 | 2 |
| AI chips | New + publisher metadata | 5/10 | 5/10 | 1 / 1 | 7 | 0 | 2 |
| NVDA | Original title | 2/7 | 2/7 | 0 / 0 | 4 | 0 | 3 |
| NVDA | New title | 2/7 | 2/7 | 0 / 0 | 4 | 0 | 3 |
| NVDA | New + publisher metadata | 3/7 | 3/7 | 0 / 0 | 5 | 0 | 3 |

## Original diagnostic: December 10, 11 and 14

The [first audit](english-brief-audit.md) motivated this change. Its thirty headlines / 26 events are a **regression set**, not new proof that the change generalizes. These rows never contained descriptions, so only title behavior is compared here.

| Watch | Inputs used | Priority at screen | Priority shown | Noise: screen / shown | Cards / 15 | Repeat slots | Days below 5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AI chips | Original title | 3/10 | 3/10 | 0 / 0 | 4 | 0 | 3 |
| AI chips | New title | 8/10 | 8/10 | 0 / 0 | 10 | 0 | 3 |
| NVDA | Original title | 1/6 | 1/6 | 0 / 0 | 2 | 0 | 3 |
| NVDA | New title | 3/6 | 3/6 | 0 / 0 | 4 | 0 | 3 |

## How to read the tables

- **Priority** means a source-checking agent assigned grade 2 for that watch. Each fraction counts distinct events, not headlines. **Noise** means grade 0; the two numbers are counts of distinct grade-0 events admitted by the gate and shown to readers. Grade 1 is background, not noise. A repeated event uses a slot without earning another hit. Up to five cards can be shown per day: 15 possible slots per watch over three days.
- **Title-only** isolates the change available even when the feed has no additional useful text. The publisher-metadata probe asks what happens if a feed provides that text. It uses the same summary sanitizer, not historical feed captures or full articles. No reference grades, event keys, labels or rationales enter ranking.
- Each case is an Eastern calendar-day pool injected under one search channel, without persisted history, direct-feed bonus, or other live content. All ranking and display stages use the product code, including its section limits. The original comparison uses the [frozen release](../scripts/_baseline_5cd3483/) and the revised one uses the new gate, tied to source hashes in the results.
- This is a small, curated, retrospective comparison with agent labels. It measures how many of the supplied events reach the queue. It cannot establish live coverage, production false-positive rates, a prospective holdout, market impact or improved MiniLM performance.

## What changed in the live brief

The AI chips and NVDA watches widen discovery for infrastructure, agreements and deployments and check two fixed feeds (Data Center Knowledge and NVIDIA Newsroom). Google News is title-only: a spot check of 400 returned descriptions found that all were headline and publisher echoes. If a supported publisher actually supplies useful text, the brief can use it for the screening decision and show a short labelled excerpt. It does not fetch individual article pages. A company announcement is still a company source, not independent validation.

On the original replay, both the signed Dorothy 3 data-center lease and the Exascale compute-services agreement reached the **AI chips** shortlist from their headlines. The original headlines and public page descriptions did not name NVIDIA. The [Dorothy 3 disclosure](https://www.sec.gov/Archives/edgar/data/64463/000149315226056297/ex99-1.htm) describes expected NVIDIA system use by a tenant customer; the [Exascale exhibit](https://www.sec.gov/Archives/edgar/data/2109869/000118518526005997/exascaleex99-1.htm) names B300 GPUs in the body. The brief does not silently infer those facts from generic titles. A synthetic feed-to-brief test confirmed that a publisher description explicitly naming NVIDIA can support the issuer match without implying a chip sale.

The live smoke check on December 16 separately got five cards for each watch, with all eight sources/queries responding for each. No Top 5 card used a publisher excerpt in that live snapshot, and the two example deals were not in those live Top 5 lists. The gated candidates and calendar-day replay are separate from the production shortlist. Market commentary is not eliminated.

## Verify with Python 3.12 (no network or trained weights)

[Sampling and label protocol](../data/english_gate_holdout/protocol.md) · [Input metadata](../data/english_gate_holdout/inputs.jsonl) · [Grades and sources](../data/english_gate_holdout/labels.jsonl) · [Per-day traces and fingerprints](../data/english_gate_holdout/results.json)

```bash
python -m scripts.compare_english_gate --check data/english_gate_holdout/results.json
python -m scripts.replay_english_brief data/english_brief_audit/inputs.jsonl --check data/english_brief_audit/rankings.json
python -m scripts.score_english_replay --gold data/english_brief_audit/labels.jsonl --inputs data/english_brief_audit/inputs.jsonl --rankings data/english_brief_audit/rankings.json --check data/english_brief_audit/scores.json
```

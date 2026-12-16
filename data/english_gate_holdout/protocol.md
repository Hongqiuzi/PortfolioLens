# English headline intake: independent date replay

## Scope and sampling

Before reviewing the candidate implementation or its output, a separate AI annotator selected **December 7, 8 and 9, 2026** (America/New_York, calendar days, UTC−05:00). Ten English-language articles per day, selected on purpose from public web search and checked on their linked pages, cover direct and customer-side news, competing platforms, soft proposals, recycled announcements, multiple reports and stock commentary. The 30 articles map to 26 same-day events. The original audit covered December 10, 11 and 14. The holdout is **earlier** and date-disjoint, not a future test. Neither pool is a random draw or a complete feed. Distinct dates do not imply fully independent subjects: companies and ongoing developments can recur.

The annotator did not see new gate code or predictions, and froze the evaluation inputs and labels separately before reporting them for evaluation. One AI annotator, not a human gold standard or inter-rater study. After inspection of results this set is regression material; retunes need fresh cases.

## Inputs and provenance

- `inputs.jsonl` contains only an opaque ID (first 12 hex characters of the SHA-256 of the UTF-8 URL), article URL, publisher host label, published timestamp, original headline, publisher description prefix and its type. Articles are ordered by ID. Use publication timestamps for chronology, not file ordering. `publisher` denotes the host, not always the author: 26 rows are syndicated or hosted on Yahoo Finance including its Canadian edition. Company announcements, wire stories and opinion pieces are mixed. They are not 30 independent sources.
- `published_at` is the linked page's structured `datePublished`, not the time of an underlying contract, a last-modified value or a simulated collection time. Convert offsets **before** assigning dates. Four timestamps past UTC midnight belong to the preceding Eastern day.
- `summary_type=publisher` means a **prefix of the linked page’s description metadata**, not a search snippet, an article excerpt selected for relevance, a generated explanation or a captured RSS field. Following whitespace normalization the first **25 minus the word count of the headline** whitespace-delimited description words are retained. This yields 3–17 words, sometimes an incomplete phrase. No missing names are added. Pages were checked retrospectively, not archived as-of; metadata may have been updated after publication. Availability, wording and length in any live feed are unknown.
- Keep a title-only replay separate from a title-plus-publisher-prefix replay. The latter is a sensitivity test for available context, **not** an estimate of RSS coverage. Do not pass URLs, event IDs, annotations, linked article bodies or corroborating sources as additional text for matching. Report how many events enter the gate as well as how many important events it recovers. Count a repeated event once per day, retained if any article on it passes.

## Labels

`labels.jsonl` contains the same opaque ID, Eastern date, event ID, per-watch grades, issuer linkage, rationale and occasionally a second primary-source URL. The article URL joined by ID is the base evidence. Assessments can use linked evidence unavailable to the gate: a miss can be due to missing context, not necessarily a faulty rule. Grade independently by watch:

- **2, check now:** a material, newly reported development with a concrete mechanism, such as a customer commitment, deployed or repriced capacity, competitor financing for accelerators, or a new regulatory disclosure. NVDA grade 2 requires a specific issuer or product connection, not mere membership in AI infrastructure. A report, disclosure or agreement is not the same as completed delivery, recognized vendor revenue or a final enforcement decision.
- **1, background:** relevant but tentative, early, unquantified, indirect or insufficiently connected to this watch for immediate review.
- **0, skip:** unrelated, unsupported issuer link, general market moves, valuation commentary or an old event without new information.

`nvda_link` describes the **underlying mechanism**, not a keyword or model input. `direct` includes company actions, named products and substantiated use by customers; `indirect` describes evidence about competition rather than direct exposure; `none` means no new supported issuer mechanism, even if a ticker appears. Grades are attention judgments, not performance forecasts or investment advice.

## Freeze

2026-12-16 07:17:17 UTC, SHA-256 of UTF-8 JSONL bytes including final line feed:

```
bb1c3d18ea6d21b4c407a8ef59353fb4558c61c8200870bb06a3689b775f2a59  inputs.jsonl
b72f88ec42cfe5ad97cc62c2297c6d2972d04eed7cba1641a844c40712212e01  labels.jsonl
```

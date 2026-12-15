# APAN 5910 report revision guide

Use this companion to revise the existing four-page report. It records checked evidence and suggested wording, not a finished submission. Canvas submission status and the version uploaded, if any, are unverified. This guide does not record a submission or a new run of the English training experiment.

**Recommended framing:** PortfolioLens asks whether semantic ranking can make a small company-news reading queue more useful. The English experiment compares models under controlled labels and a five-item budget. The separate Windows-local China AI brief demonstrates the daily workflow for AI, AIoT and Hikvision. Its BGE ranker and its evidence about business assumptions need their own evaluation.

## What the assignment needs

The assignment text lists an individual file upload due December 23 at 11:59 p.m. (confirm the displayed Canvas timezone and status). The December 9 proposal/progress note was a separate milestone. There is no formal presentation; the class discussion is separate. Submit an approximately four-page report, a runnable Git repository link (or a local Git repository archive), and links or citations to the data. The report cannot be entirely AI-written. The student should explain what they learned from using coding agents and what they reviewed or corrected.

The project uses Python and PyTorch, keeps a real Git history, and provides a runnable checkout and visual artifacts. The assignment strongly recommends uv and favors training, fine-tuning, or experimental optimization over inference alone. The [README](../README.md) provides the setup; the [development log](development-log.md), [data protocol](data.md), [results](results.md), and [chart](benchmark.svg) support the report.

| Rubric | Points | Evidence to put in the report |
| --- | ---: | --- |
| Novelty of problem or data | 10 | A fixed reading budget, indirect company references, and deduplication from excerpts to what a reader opens |
| Deep learning methods | 10 | MiniLM bi-encoder, partial PyTorch fine-tuning, deliberate negatives and a validation rule |
| Prior work | 10 | How FinER-ABSA and Sentence-BERT motivate the task and architecture, and how this project differs |
| Clarity | 10 | One question, two explicitly separate evidence tracks, and claims scoped to the labels |
| Visualization | 4 | A readable benchmark graphic and a compact source-article comparison |
| Coding agents | 10 | Evidence from Git and the student's own reflection on a specific useful step and a failure or assumption they checked |
| Model evaluation | 10 | Lexical and pretrained baselines, group split, two test pools, ranking metrics, and failure analysis |

## Four-page revision map

### 1. Question, data, and related work

Lead with the five-item queue, the company-relevance question, and why implicit references make it harder than searching for a company name. Explain how [FinER-ABSA](https://lrec.elra.info/lrec2026-main-149) supplies entity and sentiment annotations, which this project repurposes as relevance labels for a ranking task. It supplies neither materiality judgments nor future returns. [Sentence-BERT](https://aclanthology.org/D19-1410/) motivates the independent sentence and query embeddings; the [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) identifies the starting model.

- **Checked data facts.** In the [pinned sample CSV](https://github.com/JAIST-KnOWLab/FinER-ABSA/blob/01144d3d3ebdd8c5ab71369f8bcb86d0f7a54ff7/FINER-ABSA%20Dataset_sample.csv), 1,005 rows include 785 explicit, 215 implicit and five without an entity label. A usable source URL is required for article grouping. The retained 261 rows contain 85 explicit and 176 implicit labels. Thus the implicit share among labeled rows rose from 21.5% to 67.4%. Mention this shift: the experiment is especially informative about indirect references in this sample, not representative of a generic real-time financial feed.
- **Suggested research question:** “Under a five-item review budget, can a compact Transformer rank relevant company news ahead of distractors, including implicit references, and does fine-tuning improve on the pretrained encoder?”

### 2. Models, training, and what was held out

Use a small pipeline graphic: pinned corpus → normalize and group by article and duplicate text → train, validation, and test → compare rankings. The 179/37/45 sentence partition is deterministic (seed 42), chosen to cover the six companies and reference types across splits. Articles and exact duplicates were grouped before splitting. This is a single grouped split, not a temporal or new-company holdout. [Split code](../scripts/dataset.py) · [training code](../scripts/experiment.py).

- TF-IDF (unigrams and bigrams), frozen pretrained MiniLM, and MiniLM with the last two layers updated see the same queries and excerpts. The fine-tuning uses one lexically hard and one random weak negative per eligible labeled example from other article groups, yielding 358 triplets. Treat missing mentions as imperfect supervision, not verified negatives.
- Model training optimizes a softplus loss on the cosine-score margin using AdamW. Report that validation nDCG@5 first reached 0.512 at epoch 3 and selected that checkpoint after four CPU epochs. Falling training loss does not establish test improvement.
- Explain the 269-pair broad pool with weak negatives and the 62-pair single-pass Codex-reviewed pool. A reviewer could use source context that the rankers did not see. The pools share held-out articles and are not independent replications. The [review labels](../data/review_labels.csv) preserve IDs and rationales. Do not call this an independent human gold standard.

### 3. Results, one comparison figure, and one failure case

Lead with the article-level numbers when discussing what a reader would open. Use nDCG@5 to discuss ordering within the top five. Preserve the sentence-level benchmark as an experiment in the report and link the fuller tables. [Published result interpretation](results.md) · [source metrics by query](results.json) · [evaluation code](../scripts/benchmark.py).

| Test pool | Metric | TF-IDF | Pretrained MiniLM | Fine-tuned MiniLM |
| --- | --- | ---: | ---: | ---: |
| Broad (269 sentence pairs) | Sentence nDCG@5 | .473 | .801 | .878 |
| Reviewed (62 sentence pairs) | Sentence nDCG@5 | .547 | .917 | .903 |
| Broad | Article Precision@5 | .133 | .267 | .300 |
| Reviewed | Article Precision@5 | .200 | .300 | .300 |

- **Candidate interpretation:** In this sample, both MiniLM versions improved relevance ordering over TF-IDF. The additional benefit of fine-tuning depended on the pool. It helped on the broad pool; the reviewed pool favored the pretrained model slightly on ordering, and both retrieved the nine relevant company–article pairs in that pool.
- **Near-cutoff example.** In the broad pool the implicit GM excerpt S0141 moved from sixth to fifth after fine-tuning, the only additional sentence hit. Its source disambiguates the company, and the excerpt alone is uncertain. Within the reviewed subset, both encoders already rank S0141 second.
- **Sensitivity, not a new experiment.** The archived per-company broad-pool nDCG@5 changed about +.544 for GM and −.080 for Volkswagen, and did not change for the other four queries. With GM excluded as a descriptive check, the residual macro average is .900 pretrained vs. .884 fine-tuned. Keep the full six-company result primary; this check explains its fragility, rather than creating a replacement metric.
- **Denominators matter.** The six queries supply 30 fixed review slots. There are 13 positive company–sentence pairs and nine positive company–article pairs in each pool, and they can all fit within the corresponding per-company budgets. Precision@5 can reach only 13/30 at sentence level and 9/30 at article level; five Nvidia excerpts are from one article. The smaller article precision reflects what counts as one useful reading item. The 30-of-269 figure describes the review budget, not a demonstrated 89% time saving.

### 4. Product, limitations, and the student's own reflection

Update the previous draft's description of the local web interface. It previously described only the pasted/CSV English workflow; that remains the experiment at `/review`. The default `/` page now fetches the China AI/AIoT brief on open or refresh, with source-linked triage and a clearly labeled fallback. Explain which parts are evidence-based, which are model or rule estimates, and which must be checked by opening the source. You can illustrate a customer-side or disclosure-side signal and what follow-up evidence would change the interpretation.

**China validation: pending in this guide.** Add only a completed, traceable comparison and label its sample, date range, candidate count, unique event unit, and actual model/rule mode. Compare recency, fixed rules, and fixed rules plus [BGE](https://huggingface.co/BAAI/bge-small-zh-v1.5) on the same archived events and review budget with equivalent time weighting and constraints. State whether items are independently verified. Measure event-level precision and coverage of actual counterevidence when such evidence exists, ideally with a fixed, dated business assumption. Report any time-separated results as exploratory and separate from the English metrics. If evidence remains thin or a model cannot run, describe the demo and its limitations instead of supplying a number. Neither track evaluates stock returns, proves a trading effect, or establishes the suitability of advice on a portfolio.

**Author reflection: write this yourself.** The assignment asks for your actual experience; the [development log](development-log.md) can help you recall it. Use two to four sentences if that fits, and choose one or two prompts:

- What changed when you tested the pasted-news workflow that made you prefer “open the page and read”?
- Which agent suggestion did you accept, reject, or independently verify? What did you do to check it?
- Did looking at the repeated Nvidia excerpts or the GM boundary case change how you interpreted the top-five results? Explain what you noticed, if you checked it yourself.
- Pick one Chinese headline and separate what the source established from what remained a hypothesis. Would you keep it in a five-item reading queue? Why?

## Before finalizing

- [ ] Verify whether the latest available draft is the one to revise and whether the final project was already submitted. The earlier author-review copy retained a reflection prompt. Replace any such prompt with the student's own text before exporting a submission version.
- [ ] Check the actual [locked reproduction steps](../README.md#reproduce-the-experiment) from a fresh checkout and record the Git commit and commands that worked. The fine-tuned checkpoint is generated, not bundled. Repeat the path a reviewer will follow: data download, dataset check, training, chart, test suite, then the local page and model demos. Describe network requirements and any mode that did not run.
- [ ] Verify the intended Windows launch separately with [the Windows setup](../README.md#windows-x64). A cloud-hosted run cannot establish that the user's local Internet connection or package install will work. Keep the documented offline or saved-data behavior distinct from live coverage.
- [ ] In the exported report, check all four pages, the chart's readability, and the public GitHub and data links. Include the pinned sample and model links, and cite Chinese sources if they support actual results. Keep private notes, account details, and raw full articles out of Git.

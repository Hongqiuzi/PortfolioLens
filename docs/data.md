# Data and evaluation protocol

[FinER-ABSA](https://github.com/JAIST-KnOWLab/FinER-ABSA) contains English financial-news sentences with company annotations, including references that name the company and references that depend on context. See [Akkanwanich et al., LREC 2026](https://lrec.elra.info/lrec2026-main-149). Download the CSV from the pinned author revision with `uv run python scripts/audit.py --download`. Raw articles remain local.

## Source and split audit

- The sample contains 1,005 rows. 744 have blank source URLs, including five without an annotated entity. The benchmark uses the 261 sentences with usable provenance. Those 261 are grouped by normalized source URL. Identical normalized sentences, if present, join their groups and retain all company annotations.
- The [split routine](../scripts/dataset.py) generates 400 grouped allocations with seed 42. Before training, it selects by annotation coverage for six companies and both reference types, not by model scores. The chosen split has disjoint article groups and covers companies already seen in training. This is one coverage-selected split, not 400 model evaluations, a time-based holdout or a test on new companies.
- Use company names as the entity keys. In the original sample, some Tesla and Stellantis rows both have the ticker TSLA, and Toyota appears under two names. The loader uses explicit name mappings for the six benchmark companies. All three rankers get the same company queries and sentence text.

## Two evaluation pools

1. **Broad pool.** For each company, include its annotated held-out sentences. Use sentences from other companies as weak negatives, while excluding unannotated siblings from any article group with a positive for that company. A missing label can still hide a relevant mention.
2. **Reviewed pool.** Sample ten pairs per company before looking at model rankings, favoring same-industry distractors, then add two illustrative stock-split/holdings cases with incidental mentions. Codex reviewed 62 pairs against the sentence and source context where needed. A sentence counts as relevant when the target is central to the event or materially affected. An incidental mention in a list or comparison is unrelated. Uncertain pairs can be recorded and are excluded from metrics. The file stores data IDs, labels and rationales. It contains no article text.

The scorer reads only the sentence. The reviewer could use context from the source URL, so phrases that depend on a preceding paragraph may remain difficult. The reviewed sample has a higher positive rate than the broad pool. Report the pools individually and treat both as exploratory estimates. The reviewed labels are from one agent-assisted pass with no independent human agreement measurement.

## Models and precedent

TF-IDF ranks by cosine similarity using unigrams and bigrams. The second baseline mean-pools the [pretrained MiniLM sentence encoder](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), following the bi-encoder setup described by [Reimers and Gurevych, 2019](https://aclanthology.org/D19-1410/). The third model starts from the same checkpoint and fine-tunes the final two layers in PyTorch. Each training positive is paired with a lexically similar distractor and a randomly sampled distractor from other training article groups. Pick the best epoch on validation nDCG@5. Both test pools are held back from model selection.

The benchmark reports macro Precision@5, Recall@5, nDCG@5, and Recall@5 for implicit references where available. Precision@5 divides by five even when a query has fewer candidates. The article-level analysis collapses sentences in the scored pool into their source groups, ranks groups by their highest-ranked sentence, and counts a group as relevant when any judged sentence in the group is relevant. Ties in benchmark scores use a fixed hash of the company and source ID, and the evaluation emits per-company rankings.

The bundled review labels are tied to the pinned CSV byte hash and seed 42. For a different corpus or split, use `--weak-only` or provide compatible reviewed labels with `--review`.

## Live English market brief

The English edition reads [Google News US English RSS search](https://news.google.com/?hl=en-US&gl=US&ceid=US:en) and checks public technology feeds from [CNBC](https://www.cnbc.com/id/19854910/device/rss/rss.html), [TechCrunch](https://techcrunch.com/feed/), and [BBC](https://feeds.bbci.co.uk/news/technology/rss.xml). The selected preset, company, or custom topic determines the search. For AI chips and NVIDIA, the brief also checks fixed English feeds from Data Center Knowledge and the [NVIDIA Newsroom](https://nvidianews.nvidia.com/rss); the latter is a company source. Google News is treated as headline-only. Its many publisher labels do not prove that reports are independent. Continuity varies by feed and network.

The app uses local rules with source links and a bounded reading queue. In the AI chips and NVIDIA watches, supported RSS descriptions can supply context missing from the headline; the app does not open individual articles in the background. If the source only says “GPU,” that is not evidence of NVIDIA exposure. See the [intake evaluation](english-gate-validation.md) for the difference between observed feeds and a replay given publisher metadata. It does not translate the Chinese feed, run MiniLM in live mode, verify all sources, or predict price movements. No data or labeled metric from the English FinER-ABSA experiment or Chinese BGE pilot has been applied to the live English feed. English and Chinese cached briefs are kept separately.

## Live China AI brief

On load, the app reads [Google News Chinese RSS search](https://news.google.com/?hl=zh-CN&gl=CN&ceid=CN:zh-Hans) and the publisher feeds from [IT之家](https://www.ithome.com/rss/) and [雷峰网](https://www.leiphone.com/feed). By default it ranks titles with event rules. The optional `--with-bge` mode adds [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5/tree/7999e1d3359715c523056ef9478215996d62a620) for Chinese titles only. The page links to individual articles and, where available, to a separately checked source. Feed search results, publication times, and publisher names can reflect syndication. The app uses a verified event date when one is available. A candidate count measures articles the feeds returned, so it is distinct from the number of unique market events.

The live engine uses no outcome labels. The English relevance results above measure the controlled company-relevance experiment. The separate [Chinese event pilot](china_eval.md) uses source-checked retrospective snapshots and tests the headline screen and a controlled ranking ablation. It is not a live retrieval evaluation.

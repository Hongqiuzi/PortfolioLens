# Data candidates and initial decision

## First candidate: FinER-ABSA

- Source: https://github.com/JAIST-KnOWLab/FinER-ABSA
- File: `FINER-ABSA Dataset_sample.csv`
- Citation: Akkanwanich et al., *FinER-ABSA: A Benchmark for Implicit and Explicit Entity Recognition and Aspect-Based Sentiment Analysis in Financial News*, LREC-COLING 2026.
- Author documentation describes 1,000 annotated sentences plus five negative cases, 431 listed entities, and 215 implicit entity references. Raw CSV header and first rows were inspected through the GitHub connector: `SID,Sentence,URL,Entity,Ticker,Entity Type,Aspect,Sentiment,Proof`.
- Advantages: small download, existing company labels, explicit/implicit distinctions, no large scraping project. The initial raw file had 1,006 lines including the header according to the connector; full local parsing is still pending.
- Limits: entity annotation is not comprehensive relevance ground truth; an implicit entity reference is not necessarily an upstream/downstream relationship. A company not labeled in a sentence cannot automatically be considered irrelevant. Ranking labels will need a small manual audit; the test set should include multiple relevant and irrelevant candidate texts per company. Five provided negative cases alone are insufficient.
- The repository states research and business analytics use restrictions. Do not redistribute source text or assume it is licensed for unrelated use. Verify original terms before any redistribution.

## Alternatives

- EFSA: https://aclanthology.org/2024.acl-long.402/ — Chinese financial news annotated by company, industry, event, and sentiment. Useful if English data proves too sparse.
- FNSPID: https://arxiv.org/abs/2402.06698 — much larger US financial news/ticker dataset; requires more cleaning and ticker labels may be noisy.

## Evaluation design

Keep data local. Group splits by original URL, remove duplicate sentences across splits, and avoid deriving negative labels from missing annotation alone. Distinguish direct, implicit, and genuinely unrelated examples in error analysis. Test candidate pools must have manually reviewed relevance labels; if only binary labels are available, use binary ranking metrics rather than pretending to have graded labels. Tune score threshold on validation, not test.

### Full connector-side CSV audit

Parsed 1,005 records, zero malformed, 785 explicit / 215 implicit / 5 None. There were 431 distinct nonempty entity strings, 191 distinct nonempty URL strings and 1,003 distinct case-insensitive trimmed sentences. No blank entity or sentence fields, though the negative cases may contain placeholders. These are raw field counts rather than cleaned labels. The 191 source URLs are important: split by article rather than random rows to reduce leakage. A model trained only on these labels might not generalize to financial news outside this sample; validate ranking manually before claiming applicability.

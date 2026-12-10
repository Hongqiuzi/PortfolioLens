# Proposal draft — PortfolioLens

For my final project, I plan to develop a financial news ranking and filtering system that helps users identify news relevant to a selected company. The goal is to reduce information overload and make human review or downstream AI analysis more efficient.

I intend to primarily use an existing annotated financial news dataset, with FinER-ABSA as the initial candidate. It contains English-language financial news sentences and associated company labels, including both explicit and implicit company references. I plan to construct relevance examples from these annotations and manually validate a small independent evaluation set.

I will compare TF-IDF with a lightweight pretrained Transformer and the same model fine-tuned on company-news relevance examples using PyTorch. I will evaluate ranking quality and filtering performance using metrics such as Precision@K, Recall@K, and F1. I also plan to create a simple web interface where users can select a company and view ranked news.

Draft for student review; not yet submitted to Canvas. Dataset and model choices remain subject to practical validation.

"""Minimal TF-IDF baseline; rank a CSV of news text by a company query."""
import argparse
import csv
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def rank(company, news):
    if not company.strip():
        raise ValueError('Company query must not be empty')
    if not news:
        return []
    if any(not text.strip() for text in news):
        raise ValueError('News text must not be empty')
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), analyzer='word', token_pattern=r'(?u)\b\w+\b')
    matrix = vectorizer.fit_transform([company, *news])
    scores = cosine_similarity(matrix[0], matrix[1:]).ravel()
    return sorted(zip(news, map(float, scores)), key=lambda pair: -pair[1])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--company', required=True)
    p.add_argument('--csv', required=True)
    p.add_argument('--top-k', type=int, default=10)
    args = p.parse_args()
    if args.top_k < 1:
        p.error('--top-k must be positive')
    with open(args.csv, encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f)
        if 'text' not in (rows.fieldnames or []):
            p.error('CSV must contain a text column')
        news = [r['text'].strip() for r in rows if r.get('text', '').strip()]
    for i, (article, score) in enumerate(rank(args.company, news)[:args.top_k], 1):
        print(f'{i:2d}. {score:.3f}  {article}')

if __name__ == '__main__':
    main()

import csv
import math
import tempfile
import unittest
from pathlib import Path

from scripts.benchmark import evaluate, weak_pool
from scripts.dataset import Document, load_documents


class BenchmarkTests(unittest.TestCase):
    def test_duplicate_sentences_join_article_groups_and_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.csv'
            with path.open('w', encoding='utf-8', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['SID', 'Sentence', 'URL', 'Entity', 'Entity Type'])
                writer.writerow(['a', ' Shared sentence ', 'https://example.com/a?ref=1', 'Toyota', 'Implicit'])
                writer.writerow(['b', 'shared SENTENCE', 'https://example.com/b/', 'Tesla Inc', 'Explicit'])
                writer.writerow(['c', 'Next sentence', 'https://example.com/b?ref=2', 'Tesla Inc', 'Explicit'])
                writer.writerow(['d', 'Unknown source', '', 'General Motors Co', 'Explicit'])
            documents, count = load_documents(path)
        self.assertEqual(count, 4)
        self.assertEqual(len(documents), 2)
        self.assertEqual(documents[0].group, documents[1].group)
        self.assertEqual(documents[0].labels, {'toyota': 'implicit', 'tesla': 'explicit'})
        self.assertNotIn('c', weak_pool(documents)['toyota'])

    def test_rank_metrics_use_the_same_pool_and_exclude_missing_recall(self):
        labels = {'tesla': {'a': 'explicit', 'b': 'implicit', 'c': 'unrelated'},
                  'toyota': {'c': 'unrelated'}}
        scores = {'tesla': {'a': 0.7, 'b': 0.1, 'c': 0.8}, 'toyota': {'c': 0.9}}
        results = evaluate(labels, scores, k=2)
        values = results['by_company']['tesla']
        self.assertEqual(values['ranking'], ['c', 'a', 'b'])
        self.assertEqual(values['precision'], 0.5)
        self.assertEqual(values['recall'], 0.5)
        self.assertEqual(values['implicit_recall'], 0)
        self.assertTrue(math.isclose(values['ndcg'], 1 / (1 + math.log2(3))))
        self.assertIsNone(results['by_company']['toyota']['recall'])
        self.assertEqual(results['macro']['recall'], 0.5)


if __name__ == '__main__':
    unittest.main()

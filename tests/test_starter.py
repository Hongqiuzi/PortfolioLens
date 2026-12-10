import csv
import tempfile
import unittest
from pathlib import Path
from scripts.audit import audit
from scripts.rank import rank


class StarterTests(unittest.TestCase):
    def test_ranking(self):
        out = rank('Apple iPhone', ['Coffee shop expands', 'Apple launches iPhone'])
        self.assertEqual(out[0][0], 'Apple launches iPhone')
        self.assertGreater(out[0][1], out[1][1])

    def test_empty(self):
        self.assertEqual(rank('Apple', []), [])
        with self.assertRaises(ValueError):
            rank('', ['Apple'])

    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'fixture.csv'
            with path.open('w', newline='', encoding='utf-8') as f:
                w = csv.writer(f)
                w.writerow(['SID','Sentence','URL','Entity','Ticker','Entity Type'])
                w.writerow(['1','Example','https://example.com/a','Company','CO','Explicit'])
                w.writerow(['2','Example','https://example.com/a','Company','CO','Implicit'])
            result = audit(path)
            self.assertEqual(result['rows'], 2)
            self.assertEqual(result['duplicate_sentence_rows'], 1)
            self.assertEqual(result['unique_urls'], 1)
            self.assertEqual(result['entity_types'], {'Explicit':1,'Implicit':1})

if __name__ == '__main__':
    unittest.main()

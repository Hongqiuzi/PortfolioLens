import json
import unittest

from scripts.dataset import ROOT
from scripts.diagnose_english import diagnostics


class EnglishDiagnosticsTests(unittest.TestCase):
    def test_published_fixed_budget_and_company_sensitivity(self):
        result = diagnostics(json.loads((ROOT / 'docs/results.json').read_text(encoding='utf-8')), None)
        ceiling = result['fixed_budget_ceiling']['article_reviewed']
        self.assertEqual(ceiling, {'labeled_relevant': 9, 'fixed_slots': 30, 'max_precision': .3})
        weak = result['published_results']['weak']
        self.assertGreater(weak['mean_delta'], 0)
        self.assertLess(weak['mean_delta_without_gm'], 0)
        self.assertEqual(sum(value > 0 for value in weak['ndcg_at_5_delta_by_company'].values()), 1)
        self.assertNotIn('source_subset', result)

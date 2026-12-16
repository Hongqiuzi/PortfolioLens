"""Synthetic boundary cases for the offline English product replay."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.replay_english_brief import replay


def headline(key, title, stamp):
    return dict(id=key, title=title, publisher='Example', url=f'https://example.com/{key}', published_at=stamp)


class EnglishBriefReplayTests(unittest.TestCase):
    def freeze(self, *rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.jsonl'
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
            with patch('scripts.global_brief.read_rss', side_effect=AssertionError('No network')):
                return {(r['topic'], r['day']): r for r in replay(path)['runs']}

    def test_et_cutoff_and_watch_specific_screen(self):
        results = self.freeze(
            headline('A', 'Nvidia reports record quarterly earnings', '2026-12-11T04:59:59Z'),
            headline('B', 'AMD wins a contract', '2026-12-11T05:00:00Z'),
            headline('C', 'Nvidia hosts a conference', '2026-12-11T10:00:00-05:00'),
        )
        self.assertEqual(len(results), 6)
        self.assertEqual(results['NVDA', '2026-12-10']['shown_ids'], ['A'])
        day = results['NVDA', '2026-12-11']
        self.assertEqual(day['as_of'], '2026-12-12T00:00:00-05:00')
        self.assertEqual(day['chronological_ids'], ['C', 'B'])
        self.assertEqual(day['shown_ids'], [])
        self.assertEqual(results['AI chips', '2026-12-11']['shown_ids'], ['B'])
        self.assertNotIn('time_sensitivity', day)

    def test_reprints_do_not_receive_extra_slots_and_dates_are_explicit(self):
        title = 'Nvidia reports quarterly earnings'
        result = self.freeze(
            headline('A', title, '2026-12-14'),
            headline('B', title, '2026-12-14T09:00:00-05:00'),
        )['NVDA', '2026-12-14']
        self.assertEqual(result['screened_ids'], ['A', 'B'])
        self.assertEqual(result['date_only_ids'], ['A'])
        self.assertEqual(result['shown_ids'], ['A'])
        self.assertEqual(result['cards'][0]['also_reported_ids'], ['B'])
        self.assertEqual(result['time_sensitivity']['start']['shown_ids'], ['B'])
        self.assertEqual(result['time_sensitivity']['end']['shown_ids'], ['A'])
        self.assertEqual(result['time_sensitivity']['timed_only']['raw_ids'], ['B'])

    def test_unlabeled_unambiguous_nonfuture_input_only(self):
        row = headline('X', 'Nvidia cuts its forecast', '2026-12-10T10:00:00Z')
        for rows in ([dict(row, grade=2)], [dict(row, published_at='2026-12-10T12:00:00')],
                     [dict(row, published_at='2026-12-15T05:00:00Z')],
                     [row, dict(row, id='Y', url=row['url']+'?utm_source=example')],
                     [row, dict(row, url='https://example.com/other')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.freeze(*rows)


if __name__ == '__main__':
    unittest.main()

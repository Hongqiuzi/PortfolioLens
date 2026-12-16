"""Synthetic invariants; no holdout labels or tuning cases in logic."""
import unittest
from unittest.mock import patch
from scripts import compare_english_gate as gate


def headline(i, **overrides):
    return {**dict(id=i, title='Nvidia reports higher revenue', url=f'https://example.org/{i}',
                   publisher='Example', published_at='2026-12-08T01:00:00Z',
                   summary='', summary_type='none'), **overrides}


def pool(rows):
    return gate.closed_inputs(rows, ['2026-12-07'], has_metadata=True)


def label(i, e, g):
    return dict(id=i, event_id=e, ai_chips_grade=g, nvda_grade=g)


class CompareGateTests(unittest.TestCase):
    def test_no_label_leak_no_untimed_rows_no_repeated_links(self):
        for bad in (headline('x', grade=2), headline('x', published_at='2026-12-07'),
                    headline('x', published_at='2026-12-08T05:00:00Z'),
                    headline('x', summary='no provenance'),
                    headline('x', url='https://example.org/a?utm_campaign=copy')):
            with self.assertRaises(ValueError):
                pool([headline('a'), bad])

    def test_unjudged_or_inconsistent_event_fails_closed(self):
        pools = pool([headline('a'), headline('b')])
        for labels in ([label('a','e',1)], [label('a','e',2), label('b','e',0)]):
            with self.assertRaises(ValueError):
                gate.grades_by_id(labels, pools)

    def test_unique_hits_noise_and_unused_slots(self):
        pools = pool([headline(k) for k in 'abcde'])
        labels = gate.grades_by_id([label('a','e',2), label('b','e',2), label('c','x',0),
                                    label('d','y',2), label('e','z',0)], pools)
        prediction = {'raw':list('abcde'), 'screened':list('abce'), 'deduped':list('abc'),
                      'shown':list('abc')}
        counts = gate.assess_day(prediction, labels, 'NVDA', pools['2026-12-07'])
        self.assertEqual([counts[k] for k in ('raw_grade2','screened_grade2','screened_grade0',
                                             'shown_grade2','shown_grade0','underfilled_days',
                                             'repeated_slots')], [2,1,2,1,1,1,1])

    def test_publisher_metadata_is_separate_from_feed_and_title_arms(self):
        pools = pool([headline('a', summary_type='publisher', summary='A publisher description'),
                      headline('b', summary_type='rss', summary='A genuine feed snippet')])
        traces = []
        def trace(rows, day, watch, *, engine, summaries):
            traces.append((engine, summaries))
            return dict(raw_ids=['a','b'], screened_ids=[], deduped_ids=[], shown_ids=[])
        with patch.object(gate.frozen, 'replay_day', side_effect=trace), \
             patch.object(gate.briefing, 'feed_summary', side_effect=lambda value, title: value[:3], create=True):
            result = gate.predict(pools, with_metadata=True)
        self.assertEqual(set(result), {'baseline_title', 'revised_title',
                                      'revised_observed_rss', 'revised_publisher_probe'})
        self.assertEqual([m for _,m in traces], [{}, {}, {}, {}, {'b':'A g'}, {'b':'A g'},
                                                  {'a':'A p','b':'A g'}, {'a':'A p','b':'A g'}])

    def test_old_and_new_runs_are_offline_and_titles_are_not_summaries(self):
        pools = pool([headline('a')])
        with patch('scripts.global_brief.read_rss', side_effect=AssertionError('Network')):
            runs = gate.predict(pools, with_metadata=True)
        self.assertEqual(set(runs), {'baseline_title', 'revised_title'})
        for run in runs.values():
            self.assertEqual(run['NVDA']['2026-12-07']['shown'], ['a'])
        with self.assertRaises(ValueError):
            gate.frozen.replay_day(pools['2026-12-07'], '2026-12-07', 'NVDA', summaries={'a':'test'})


if __name__ == '__main__':
    unittest.main()

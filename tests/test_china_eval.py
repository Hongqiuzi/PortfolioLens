import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.briefing import AIOT_TOPIC
from scripts.china_eval import BGE, CHRONO, FLOOR, RULES, eval_events, parse_events, tie_id


FIELDS = ('snapshot_at', 'event_id', 'headline', 'published_at', 'source_url',
          'label', 'risk_relevant', 'rationale', 'source')


def make_csv(*examples):
    data = io.StringIO(newline='')
    writer = csv.DictWriter(data, fieldnames=FIELDS)
    writer.writeheader()
    for index, fields in enumerate(examples):
        writer.writerow({
            'snapshot_at': '2026-12-14', 'event_id': str(index),
            'headline': '机器视觉行业订单公布', 'published_at': '2026-12-14',
            'source_url': f'https://example.com/event/{index}', 'label': 0,
            'risk_relevant': 0, 'rationale': 'for testing only', 'source': '来源',
            **fields,
        })
    return data.getvalue().encode('utf-8')


class FixtureModel:
    def __init__(self, margins):
        self.by_title = margins
        self.seen = []

    def margins(self, titles):
        self.seen.extend(titles)
        return [self.by_title[title] for title in titles]


class ChinaBenchmarkTests(unittest.TestCase):
    def test_ablation_shares_pool_and_floor_only_drops(self):
        direct = '海康威视发布年度业绩预告'
        challenge = '机器视觉企业客户终止订单，导致部分业务交付延期'
        ads = '海康威视发布企业招采倒计时'
        events = parse_events(make_csv(
            dict(event_id='financial', headline=direct, label=2, published_at='2026-12-13'),
            dict(event_id='risk', headline=challenge, label=2, risk_relevant=1),
            dict(event_id='noise', headline=ads, label=0),
        ))
        model = FixtureModel({direct: -0.09, challenge: 0.2})
        evaluated = eval_events(events, AIOT_TOPIC, k=2, model=model)
        frame = evaluated['snapshots'][0]
        methods = frame['methods']
        self.assertEqual(sorted(model.seen), sorted([direct, challenge]))
        self.assertEqual(frame['rule_eligible_ids'], ['financial', 'risk'])
        self.assertEqual(frame['screened_out'], {'noise': 'no_matching_rules'})
        self.assertEqual(methods[CHRONO]['ranked_event_ids'], ['risk', 'financial'])
        self.assertEqual(methods[RULES]['ranked_event_ids'], ['financial', 'risk'])
        self.assertEqual(methods[BGE]['ranked_event_ids'], ['risk', 'financial'])
        self.assertEqual(methods[FLOOR]['ranked_event_ids'], ['risk'])
        self.assertEqual(methods[FLOOR]['precision_at_k'], 0.5)
        self.assertEqual(methods[FLOOR]['precision_when_shown'], 1.0)
        self.assertEqual(methods[FLOOR]['challenge_recall_at_k'], 1.0)

    def test_known_tuned_examples_are_not_counted_in_gold(self):
        events = parse_events(make_csv(
            dict(event_id='known', headline='海康机器人终止分拆上市', label=2, risk_relevant=1),
            dict(event_id='ordinary', headline='机器视觉企业披露采购订单', label=1),
        ))
        row = eval_events(events, AIOT_TOPIC)['snapshots'][0]
        self.assertEqual(row['known_examples_excluded'], ['known'])
        self.assertEqual(row['events_scored'], 1)
        self.assertEqual(row['challenging_events'], 0)
        self.assertIsNone(row['methods'][RULES]['challenge_covered_at_k'])

    def test_prefilter_misses_are_visible_in_unconditional_metrics(self):
        events = parse_events(make_csv(
            dict(event_id='eligible', headline='机器视觉企业披露采购订单', label=2),
            dict(event_id='missed', headline='地方制造业客户停止资助关键工厂视觉改造', label=2,
                 risk_relevant=1),
        ))
        row = eval_events(events, AIOT_TOPIC, k=2)['snapshots'][0]
        metrics = row['methods'][RULES]
        self.assertEqual(row['screened_out_challenging'], ['missed'])
        self.assertEqual(metrics['ndcg_after_rule_screen_at_k'], 1)
        self.assertLess(metrics['ndcg_at_k'], 1)
        self.assertEqual(metrics['challenge_recall_at_k'], 0)

    def test_date_only_rows_do_not_fake_intraday_order(self):
        events = parse_events(make_csv(
            dict(event_id='morning', published_at='2026-12-14T08:00:00+08:00'),
            dict(event_id='dayonly', published_at='2026-12-14', snapshot_at='2026-12-14T23:59:59+08:00'),
        ))
        row = eval_events(events, AIOT_TOPIC)['snapshots'][0]
        self.assertEqual(row['methods'][CHRONO]['ranked_event_ids'],
                         sorted(['morning', 'dayonly'], key=tie_id))
        self.assertEqual(row['day_only_publication_times'], 1)

    def test_rejects_challenge_without_relevance_and_temporal_leakage(self):
        with self.assertRaisesRegex(ValueError, 'thesis-challenging'):
            parse_events(make_csv(dict(label=1, risk_relevant=1)))
        with self.assertRaisesRegex(ValueError, 'published after'):
            parse_events(make_csv(dict(published_at='2026-12-15T00:00:00+08:00')))
        with self.assertRaisesRegex(ValueError, 'timezone'):
            parse_events(make_csv(dict(published_at='2026-12-14T12:00:00')))
        with self.assertRaisesRegex(ValueError, 'duplicate event ID'):
            parse_events(make_csv(dict(event_id='repeat'), dict(event_id='repeat', snapshot_at='2026-12-15')))

    def test_no_fake_semantic_scores_when_bge_unavailable(self):
        class Unavailable:
            def margins(self, titles):
                raise OSError('model not installed')

        result = eval_events(parse_events(make_csv({})), AIOT_TOPIC, model=Unavailable())
        self.assertEqual(result['model']['status'], 'unavailable')
        self.assertNotIn(BGE, result['macro_by_snapshot'])
        self.assertEqual(result['snapshots'][0]['semantic_margins'], {})

    def test_rules_only_cli_reads_and_writes_json(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / 'input.csv'
            output = Path(directory) / 'results.json'
            csv_path.write_bytes(make_csv({}))
            subprocess.run([sys.executable, '-B', '-m', 'scripts.china_eval', '--rules-only',
                            '--events', str(csv_path), '--output', str(output)], check=True)
            result = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(result['model']['status'], 'not_requested')
            self.assertEqual(result['snapshot_count'], 1)
            self.assertIn('data_sha256', result)
            self.assertIn('briefing_py_sha256', result)

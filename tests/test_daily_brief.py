"""Offline acceptance tests: a slot should buy a new fact, not another copy."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.brief_history import BriefHistory
from scripts.briefing import (
    AIOT_RISK, CHANNELS, Headline, build_brief, classify_stage, priority_score, rank_by_market_relevance,
    story_details,
)
from scripts.disclosures import DETAIL_BASE, ISSUER_SOURCE, parse_disclosures

NOW = datetime(2026, 12, 14, 6, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def report(title, key='news', when=NOW, publisher='证券时报'):
    return Headline(title, publisher, when, 'https://news.google.com/rss/articles/' + key)


def company(*articles):
    return lambda q: list(articles) if q == CHANNELS[0].query else []


def unavailable(_):
    raise RuntimeError('cannot connect')


class LiveDesignTests(unittest.TestCase):
    def test_risk_is_not_a_small_bid_or_a_denial(self):
        entries = [report('海康威视部分项目招标终止', 'stop'),
                   report('海康威视否认订单取消', 'denied')]
        rows = build_brief('海康', lambda q: entries if q == AIOT_RISK.query else [], NOW)['items']
        self.assertEqual([(row['title'], row['challenge']) for row in rows],
                         [(entries[1].title, False), (entries[0].title, True)])
        self.assertIn('澄清', rows[0]['impact'])

    def test_stage_language_is_not_proof_of_completion(self):
        self.assertEqual(classify_stage('尚未签约'), '尚未确认')
        self.assertEqual(classify_stage('预计完成交付'), '计划 / 预期')
        self.assertEqual(classify_stage('拟获批'), '计划 / 预期')
        self.assertEqual(classify_stage('股东会审议通过'), '股东会已通过')

    def test_risk_and_current_news_share_five_slots(self):
        headlines = ['业绩预告', '回购', '投产', '盈利承压', '订单取消', '采购2000万元', '机器视觉设备扩产']
        rows = [report('海康威视' + title, str(i)) for i, title in enumerate(headlines)]
        result = build_brief('海康', company(*rows), NOW)
        self.assertEqual(len(result['items']), 5)
        self.assertEqual(sum(r['challenge'] for r in result['items']), 2)

    def test_equivalent_rule_score_and_soft_semantic_ranking(self):
        c = story_details(report('海康威视部分项目招标终止'), CHANNELS[0], True)
        base = rank_by_market_relevance([c], None, NOW)
        zero = Mock()
        zero.margins.return_value = [0.0]
        self.assertEqual(base[0], rank_by_market_relevance([c], zero, NOW)[0])
        self.assertEqual(priority_score(1, 4, NOW - DAY*7, NOW), 4.5)
        zero.margins.return_value = [-0.7]
        self.assertEqual(len(rank_by_market_relevance([c], zero, NOW)[0]), 1)
        self.assertEqual(rank_by_market_relevance([c], zero, NOW, minimum_margin=-0.065)[0], [])
        zero.margins.return_value = [float('nan')]
        self.assertEqual(rank_by_market_relevance([c], zero, NOW), base)

    def test_public_listing_is_date_only_and_issuer_scoped(self):
        link = '/corp/view/vCB_AllBulletinDetail.php?stockid=002415&amp;id=12757885'
        fragment = f"2026-12-12&nbsp;<a target='_blank' href='{link}'>海康威视：关于召开2026年第二次临时股东会的通知</a>"
        parsed = list(parse_disclosures(fragment + fragment.replace('002415', '000111')))
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0][2], DETAIL_BASE + '12757885')
        raw = Headline('海康威视：2026年第二次临时股东会决议公告', ISSUER_SOURCE, NOW, 'https://example.test/notice', True)
        item = build_brief('海康', company(raw), NOW)['items'][0]
        self.assertEqual(item['published_precision'], 'date')
        self.assertEqual(item['event_date'], '')
        self.assertNotIn('已通过', item['event_stage'])

    def test_primary_filing_and_meeting_are_one_checked_case(self):
        disclosure = Headline('海康威视：关于终止分拆所属子公司杭州海康机器人股份有限公司上市的公告',
                              ISSUER_SOURCE, NOW - DAY*2, DETAIL_BASE + '12757889', True)
        meeting = Headline('海康威视：关于召开2026年第二次临时股东会的通知',
                           ISSUER_SOURCE, NOW - DAY*2, DETAIL_BASE + '12757885', True)
        press = report('海康威视终止分拆机器人子公司上市，已筹划5年', 'press')
        ticker = report('002415终止分拆，撤回子公司IPO申请', 'ticker')
        ipo = report('海康机器人60亿元IPO计划终止，曾遭监管问询', 'ipo')
        with (patch('scripts.briefing.issuer_headlines', return_value=[meeting, disclosure]),
              patch('scripts.briefing.fetch_headlines', side_effect=company(press, ticker, ipo)),
              patch('scripts.briefing.read_rss', return_value=[])):
            brief = build_brief('海康', now=NOW)
        self.assertEqual(len(brief['items']), 1)
        row = brief['items'][0]
        self.assertEqual(row['url'], disclosure.url)
        self.assertEqual({r['url'] for r in row['also_reported']}, {meeting.url, press.url, ticker.url, ipo.url})
        self.assertIn('12 月 28 日', row['next_check'])
        self.assertIn('不能据此判断', row['impact'])

    def test_two_firms_same_approval_different_angles(self):
        a = report('由电商服务跨界机器视觉！狮头股份收购利珀科技获批，提示业绩承诺风险', 'a')
        b = report('狮头股份拟6.62亿元收购利珀科技获批，切入机器视觉领域', 'b')
        c = report('狮头股份收购利珀科技获证监会注册批复，推进机器视觉业务布局', 'c')
        result = build_brief('海康', lambda q: [a, b, c] if q == CHANNELS[2].query else [], NOW)
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(len(result['items'][0]['also_reported']), 2)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.first = report('海康威视智慧园区重大合同拟签约')
        self.next = report('海康威视智慧园区重大合同已签约', 'signed', NOW + DAY)

    def brief(self, fetch, now, topic='海康'):
        # Reopen on every request to test restart behavior rather than just in-memory state.
        return build_brief(topic, fetch, now, history=BriefHistory(self.root))

    def test_outage_retains_snapshot_time_and_reports_current_failures(self):
        old = self.brief(company(self.first), NOW)
        for fn in (unavailable, lambda q: [] if q == CHANNELS[0].query else unavailable(q)):
            result = self.brief(fn, NOW + DAY)
            self.assertTrue(result['cached'])
            self.assertEqual(result['status'], 'partial')
            self.assertEqual(result['cached_at'], old['fetched_at'])
            self.assertEqual(result['refresh_attempt_at'], (NOW + DAY).isoformat())
            self.assertIn('failed', [d['state'] for d in result['source_health']])
        self.assertFalse(self.brief(unavailable, NOW + DAY, '工业软件')['cached'])
        self.assertFalse(self.brief(unavailable, NOW + DAY*15)['cached'])

    def test_complete_unrelated_result_prevents_resurrection(self):
        self.brief(company(self.first), NOW)
        empty = self.brief(company(report('某市高速铁路工程建设中标')), NOW + DAY)
        self.assertEqual(empty['items'], [])
        self.assertFalse(empty['cached'])
        self.assertEqual(self.brief(unavailable, NOW + DAY*2)['status'], 'unavailable')

    def test_same_day_repeat_then_new_stage_and_no_rollback(self):
        self.brief(company(self.first), NOW)
        repeat = self.brief(company(self.first), NOW + timedelta(hours=1))['items'][0]
        self.assertEqual((repeat['change'], repeat['section']), ('seen', 'fresh'))
        copied = self.brief(company(report(self.first.title, 'copy', NOW + DAY)), NOW + DAY)['items'][0]
        self.assertEqual((copied['change'], copied['section']), ('seen', 'background'))
        updated = self.brief(company(self.next), NOW + DAY + timedelta(hours=2))['items'][0]
        self.assertEqual((updated['change'], updated['previous_stage']), ('update', '拟议'))
        stale = self.brief(company(self.first), NOW + DAY*2)['items'][0]
        self.assertEqual((stale['change'], stale['event_stage'], stale['section']), ('seen', '签约', 'background'))
        self.assertEqual(stale['url'], self.next.url)
        reprint = report(self.first.title, 'late-copy', NOW + DAY*2)
        later = self.brief(company(reprint), NOW + DAY*2)['items'][0]
        self.assertEqual((later['change'], later['event_stage'], later['url']),
                         ('seen', '签约', self.next.url))

    def test_corrupt_cache_does_not_hide_outage(self):
        self.brief(company(self.first), NOW)
        next(self.root.glob('*.json')).write_text('{', encoding='utf-8')
        self.assertEqual(self.brief(unavailable, NOW + DAY)['status'], 'unavailable')


if __name__ == '__main__':
    unittest.main()

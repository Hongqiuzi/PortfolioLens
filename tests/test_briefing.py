import unittest
from datetime import datetime, timedelta, timezone

from scripts.briefing import AIOT_TOPIC, CHANNELS, DEFAULT_TOPIC, Headline, build_brief

NOW = datetime(2026, 12, 11, 18, tzinfo=timezone.utc)


def headline(title, slug, age=0, source='证券时报'):
    return Headline(title, source, NOW - timedelta(days=age), f'https://news.google.com/rss/articles/{slug}')


def feeds(company=(), security=(), vision=()):
    return {channel.query: items for channel, items in zip(CHANNELS, (company, security, vision))}.__getitem__


class BriefTests(unittest.TestCase):
    def test_hikvision_listing_story_carries_filing_and_deduplicates(self):
        first = headline('海康威视终止分拆海康机器人拟赴创业板上市', 'one')
        second = headline('海康威视：终止分拆海康机器人至创业板上市并撤回相关申请', 'two')
        brief = build_brief('AIoT', feeds(company=[first, second]), now=NOW)
        self.assertEqual(brief['topic'], AIOT_TOPIC)
        self.assertEqual(brief['seen'], 2)
        self.assertEqual(len(brief['items']), 1)
        item = brief['items'][0]
        self.assertEqual(item['relation'], '海康直接相关')
        self.assertIn('尚需股东会审议', item['impact'])
        self.assertIn('static.cninfo.com.cn', item['verification_url'])

    def test_keep_sector_signals_and_filter_small_awards_and_compute_noise(self):
        tiny = headline('海康威视中标：银行支行摄像机采购竞价成交', 'tiny')
        meaningful = headline('海康威视中标1200万元视频监控项目', 'material')
        unrelated = headline('智慧园区AI基础设施工程项目中标', 'compute')
        relevant = headline('某县智慧园区视频监控设备采购项目中标', 'video')
        unrelated_old = headline('工业相机供应商启动并购', 'old', age=20)
        peer = headline('凌云光买下丹麦相机公司', 'peer')
        promotion = headline('倒计时2天！移动机器人采购节来了', 'promo')
        brief = build_brief('海康威视', feeds([tiny, meaningful], [unrelated, relevant], [peer, unrelated_old, promotion]),
                            now=NOW)
        self.assertTrue(brief['items'][0]['url'].endswith('/material'))
        self.assertEqual({row['url'].rsplit('/', 1)[-1] for row in brief['items']}, {'material', 'peer', 'video'})
        self.assertEqual(brief['items'][1]['relation'], '板块信号')

    def test_show_feed_failure_separately_from_no_important_news(self):
        def missing(query):
            raise RuntimeError('temporary source error')
        failed = build_brief('AIoT', missing, now=NOW)
        self.assertEqual(failed['status'], 'unavailable')
        self.assertEqual(len(failed['unavailable']), 3)
        self.assertEqual(build_brief('AIoT', feeds(), now=NOW)['status'], 'live')

    def test_main_ai_watchlist_runs_model_and_still_covers_aiot(self):
        chip = headline('国产算力设备交付进入批量阶段', 'chip')
        hardware = headline('海康威视发布季度业绩预告', 'hai')

        def fetch(query):
            if '国产算力' in query:
                return [chip]
            return [hardware] if '"海康威视"' in query else []

        class TestModel:
            def margins(self, titles):
                return [0.25 if value == chip.title else 0.0 for value in titles]

        brief = build_brief('中国 AI', fetch, now=NOW, model=TestModel())
        self.assertEqual(brief['topic'], DEFAULT_TOPIC)
        self.assertEqual(brief['ranker'], 'bge-small-zh-v1.5')
        self.assertEqual(brief['items'][0]['title'], chip.title)
        self.assertIn('机器视觉与工业自动化', brief['channels'])

    def test_syndicated_policy_story_is_shown_once(self):
        from scripts.briefing import AI_CHANNELS
        policy = headline('进一步完善人工智能企业融资支持体系', 'policy-one')
        duplicate = headline('潘功胜：中国人民银行将进一步完善人工智能企业融资支持体系', 'policy-two')
        brief = build_brief('AI', lambda q: [policy, duplicate] if q == AI_CHANNELS[2].query else [], now=NOW)
        self.assertEqual(len(brief['items']), 1)
        self.assertEqual(brief['items'][0]['event_date'], '2026-12-03')

    def test_standard_api_tier_is_pricing_and_not_regulation(self):
        from scripts.briefing import AI_CHANNELS
        launch = headline('阿里巴巴发布视频生成大模型，标准版API最低0.3元/秒', 'api')
        brief = build_brief('AI', lambda query: [launch] if query == AI_CHANNELS[1].query else [], now=NOW)
        self.assertEqual(brief['items'][0]['event'], '商用与定价')
        self.assertEqual(brief['recent'], 1)

    def test_fund_marketing_does_not_pass_as_a_company_event(self):
        from scripts.briefing import AI_CHANNELS
        story = headline('云厂商资本开支高企，国产算力ETF长期成长确定性较强', 'fund-ad')
        brief = build_brief('AI', lambda query: [story] if query == AI_CHANNELS[0].query else [], now=NOW)
        self.assertEqual(brief['items'], [])
        self.assertEqual(brief['seen'], 1)

    def test_custom_topic_uses_matching_news_and_rejects_punctuation_only(self):
        actual = headline('工业软件企业获新订单', 'software')
        unrelated = headline('高铁设备企业获新订单', 'other')
        brief = build_brief('工业软件', lambda query: [actual, unrelated], now=NOW)
        self.assertEqual([row['title'] for row in brief['items']], [actual.title])
        with self.assertRaises(ValueError):
            build_brief('!!', lambda query: [], now=NOW)


if __name__ == '__main__':
    unittest.main()

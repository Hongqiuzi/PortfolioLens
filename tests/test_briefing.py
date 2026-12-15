import unittest
from datetime import datetime, timedelta, timezone

from scripts.briefing import AIOT_TOPIC, AI_CHANNELS, AI_RISK, CHANNELS, DEFAULT_TOPIC, Headline, build_brief

NOW = datetime(2026, 12, 11, 18, tzinfo=timezone.utc)


def headline(title, slug, age=0, source='证券时报'):
    return Headline(title, source, NOW - timedelta(days=age), f'https://news.google.com/rss/articles/{slug}')


def feeds(company=(), security=(), vision=()):
    results = {channel.query: items for channel, items in zip(CHANNELS, (company, security, vision))}
    return lambda query: results.get(query, ())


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
        self.assertEqual(len(failed['unavailable']), 4)
        self.assertEqual(build_brief('AIoT', feeds(), now=NOW)['status'], 'partial')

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
        policy = headline('进一步完善人工智能企业融资支持体系', 'policy-one')
        duplicate = headline('潘功胜：中国人民银行将进一步完善人工智能企业融资支持体系', 'policy-two')
        brief = build_brief('AI', lambda q: [policy, duplicate] if q == AI_CHANNELS[2].query else [], now=NOW)
        self.assertEqual(len(brief['items']), 1)
        self.assertEqual(brief['items'][0]['event_date'], '2026-12-03')
        self.assertEqual(brief['items'][0]['section'], 'background')
        self.assertEqual(brief['recent'], 2)

    def test_standard_api_tier_is_pricing_and_not_regulation(self):
        launch = headline('阿里巴巴发布视频生成大模型，标准版API最低0.3元/秒', 'api')
        brief = build_brief('AI', lambda query: [launch] if query == AI_CHANNELS[1].query else [], now=NOW)
        self.assertEqual(brief['items'][0]['event'], '商用与定价')
        self.assertEqual(brief['recent'], 1)

    def test_fund_marketing_does_not_pass_as_a_company_event(self):
        stories = [
            headline('云厂商资本开支高企，国产算力ETF长期成长确定性较强', 'fund-ad'),
            headline('国产算力设备订单增长，多款算力ETF获关注', 'fund-focus'),
        ]
        brief = build_brief('AI', lambda query: stories if query == AI_CHANNELS[0].query else [], now=NOW)
        self.assertEqual(brief['items'], [])
        self.assertEqual(brief['seen'], 2)

    def test_risk_search_reserves_space_without_promoting_old_or_unrelated_reports(self):
        expansion = headline('国产算力供应商上线新产能并披露交付计划', 'expansion', source='财联社')
        risk = headline('国产算力设备需求放缓', 'risk', age=4, source='中国证券报')
        older_risk = headline('AI芯片出口限制收紧', 'old-risk', age=9, source='上海证券报')
        unrelated = headline('国内高铁的需求放缓', 'unrelated')
        reports = {
            AI_CHANNELS[0].query: [expansion],
            AI_RISK.query: [risk, older_risk, unrelated],
        }
        brief = build_brief('AI', lambda query: reports.get(query, ()), now=NOW)
        self.assertEqual(
            [(item['title'], item['section']) for item in brief['items']],
            [(expansion.title, 'fresh'), (risk.title, 'challenge'), (older_risk.title, 'background')],
        )

    def test_export_license_restrictions_are_a_challenge_even_in_the_normal_feed(self):
        report = headline('美国收紧AI芯片出口许可，中国加快构建算力底座', 'license')
        brief = build_brief('AI', lambda query: [report] if query == AI_CHANNELS[0].query else [], now=NOW)
        self.assertEqual([item['section'] for item in brief['items']], ['challenge'])

    def test_rewritten_pricing_story_is_deduplicated(self):
        launch = headline('阿里推出 HappyWan 视频生成大模型，API最低0.3元/秒', 'launch', source='证券时报')
        rewrite = headline('视频生成大模型 HappyWan 单秒仅0.3元/秒，现已上线API', 'rewrite', source='IT之家')
        brief = build_brief('AI', lambda q: [launch, rewrite] if q == AI_CHANNELS[1].query else [], now=NOW)
        self.assertEqual([item['title'] for item in brief['items']], [launch.title])

    def test_model_launch_is_merged_across_market_angles(self):
        launch = headline('阿里发布视频大模型：45秒直出，0.6元/秒', 'release', age=4)
        pricing = headline('视频大模型竞争：阿里HappyWan携45秒长视频搅动API价格战', 'competition', age=2.5)
        reports = {AI_CHANNELS[1].query: [launch], AI_RISK.query: [pricing]}
        brief = build_brief('AI', lambda query: reports.get(query, ()), now=NOW)
        self.assertEqual(len(brief['items']), 1)

    def test_publisher_family_cannot_dominate_the_brief(self):
        chip = headline('国产算力设备扩产', 'chip', source='新浪财经')
        commercial = headline('国产大模型扩大推理部署并与企业签约', 'contract', source='Sina')
        peer = headline('智谱大模型公布营收', 'peer', source='新浪财经')
        alternate = headline('海康威视发布季度业绩', 'company', source='财联社')
        reports = {
            AI_CHANNELS[0].query: [chip],
            AI_CHANNELS[1].query: [commercial, peer],
            CHANNELS[0].query: [alternate],
        }
        brief = build_brief('AI', lambda query: reports.get(query, ()), now=NOW)
        self.assertEqual(sum(item['source'].startswith(('新浪', 'Sina')) for item in brief['items']), 2)
        self.assertIn(alternate.title, [item['title'] for item in brief['items']])

    def test_custom_topic_uses_matching_news_and_rejects_punctuation_only(self):
        actual = headline('工业软件企业获新订单', 'software')
        unrelated = headline('高铁设备企业获新订单', 'other')
        brief = build_brief('工业软件', lambda query: [actual, unrelated], now=NOW)
        self.assertEqual([row['title'] for row in brief['items']], [actual.title])
        with self.assertRaises(ValueError):
            build_brief('!!', lambda query: [], now=NOW)


if __name__ == '__main__':
    unittest.main()

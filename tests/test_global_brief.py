import hashlib
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from scripts.brief_history import BriefHistory
from scripts.briefing import Headline
from scripts.global_brief import GLOBAL_DEFAULT_TOPIC, PRESETS, _search, build_global_brief, watch_topic

NOW = datetime(2026, 12, 15, 16, tzinfo=timezone.utc)


def headline(title, *, source='Example News', hours=2, url=None):
    slug = hashlib.sha256(title.encode()).hexdigest()[:10]
    return Headline(title, source, NOW - timedelta(hours=hours), url or f'https://example.com/{slug}')


def build(topic, *headlines, **kwargs):
    return build_global_brief(topic, fetch=lambda _: headlines, now=NOW, **kwargs)


def offline(_):
    raise RuntimeError('Public feed is down.')


class GlobalBriefTests(unittest.TestCase):
    def test_presets_aliases_and_ticker_are_displayed_consistently(self):
        self.assertEqual(tuple(PRESETS), (GLOBAL_DEFAULT_TOPIC, 'AI chips', 'Cloud & software',
                                         'Cybersecurity', 'EV & mobility'))
        self.assertEqual(watch_topic('  seMIConDuctors  ').label, 'AI chips')
        queries = []

        def fetch(query):
            queries.append(query)
            return [headline('Nvidia reports earnings and new revenue guidance'),
                    headline('NVDA updates its revenue guidance'),
                    headline('Other chip company reports record earnings')]

        brief = build_global_brief('$NVDA', fetch=fetch, now=NOW)
        self.assertEqual(brief['topic'], 'Nvidia')
        self.assertEqual(len(queries), 2)
        self.assertTrue(all('"Nvidia"' in query and '"NVDA"' in query for query in queries))
        self.assertEqual({item['title'] for item in brief['items']},
                         {'Nvidia reports earnings and new revenue guidance', 'NVDA updates its revenue guidance'})

    def test_custom_input_is_literal_and_requests_fixed_english_endpoint(self):
        queries = []

        def fetch(query):
            queries.append(query)
            return []

        build_global_brief('Renewable Energy & Storage', fetch=fetch, now=NOW)
        with patch('scripts.global_brief.read_rss', return_value=()) as rss:
            _search(queries[0])
        url, domain = rss.call_args.args
        parts = urlsplit(url)
        params = parse_qs(parts.query)
        self.assertEqual((parts.scheme, parts.hostname, parts.path, domain),
                         ('https', 'news.google.com', '/rss/search', 'news.google.com'))
        self.assertIn('"Renewable Energy & Storage"', params['q'][0])
        self.assertTrue(params['q'][0].endswith('when:14d'))
        self.assertEqual((params['hl'], params['gl'], params['ceid']), (['en-US'], ['US'], ['US:en']))
        for invalid in ('', '-', 'a' * 81, 'https://example.com', 'Tesla" OR "Nvidia', 'site:example.com'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                watch_topic(invalid)

    def test_rule_cards_have_dates_and_provenance_and_fit_five_slots(self):
        duplicate = 'Nvidia reports quarterly earnings and guidance'
        forecasts = headline(duplicate, source='Reuters', url='https://reuters.example.com/nvidia')
        brief = build(
            'AI chips',
            forecasts,
            headline(duplicate, source='Example Wire', url='https://example.com/syndicated'),
            headline('Nvidia reportedly halts AI chip shipments to China', source='Reuters'),
            headline('TSMC pauses planned semiconductor production in Arizona'),
            headline('Broadcom cuts the outlook for AI chip sales'),
            headline('Micron announces $4 billion investment in a new fab'),
            headline('Intel wins a chip manufacturing contract'),
            headline('AMD raises its quarterly earnings guidance', hours=65),
            headline('Nvidia mentions a new design', hours=1),
            headline('Who released the best laptop deals on AI chips today'),
            headline('AI chips profit forecast for next week', hours=-2),
            headline('Nvidia quarterly guidance from last month', hours=24 * 15),
        )
        self.assertEqual(brief['market'], 'global')
        self.assertEqual(brief['ranker'], 'rules')
        self.assertEqual(brief['status'], 'live')
        self.assertEqual(len(brief['items']), 5)
        self.assertEqual(sum(item['section'] == 'challenge' for item in brief['items']), 2)
        self.assertEqual([item['title'] for item in brief['items']].count(duplicate), 1)
        lead = next(item for item in brief['items'] if item['title'] == duplicate)
        self.assertEqual(lead['source'], 'Reuters')
        self.assertEqual(lead['published'], forecasts.published.isoformat())
        self.assertEqual(lead['published_precision'], 'time')
        self.assertEqual(lead['verification_url'], '')
        self.assertIn('not independently verified', lead['evidence_status'])
        self.assertEqual(lead['also_reported'][0]['url'], 'https://example.com/syndicated')
        self.assertTrue(all(item['next_check'] for item in brief['items']))
        risk = next(item for item in brief['items'] if 'reportedly' in item['title'])
        self.assertEqual(risk['event_stage'], 'Unconfirmed headline report')

    def test_recent_time_and_background_are_distinct_and_no_ai_substrings(self):
        brief = build(
            'AI',
            headline('AI infrastructure contract signed'),
            headline('OpenAI announces a commercial rollout', hours=72),
            headline('Semiconductors regulatory decision announced', hours=24 * 6),
            headline('Airline raises earnings guidance'),
            headline('A retailer explains email orders for regular customers'),
        )
        self.assertEqual([row['section'] for row in brief['items']], ['fresh', 'background', 'background'])
        self.assertEqual(brief['recent'], 3)  # counts raw recent headlines before screening
        self.assertEqual(brief['seen'], 5)

    def test_cybersecurity_is_an_industry_watchlist_not_an_incident_feed(self):
        brief = build(
            'Cybersecurity',
            headline('CrowdStrike exceeds earnings expectations as revenue rises'),
            headline('Palo Alto Networks announces new enterprise contract'),
            headline('Endpoint security startup secures $100 million in funding'),
            headline('Cybersecurity researchers present vulnerability findings at an event'),
            headline('Cybersecurity startup raises money to build phishing tools'),
            headline('Cybersecurity panel explores industry norms'),
            headline('Earnings grow for an unrelated manufacturer'),
        )
        titles = [item['title'] for item in brief['items']]
        self.assertEqual(len(titles), 3)
        self.assertTrue(any('earnings' in title for title in titles))
        self.assertTrue(any('contract' in title for title in titles))
        self.assertTrue(any('funding' in title for title in titles))

    def test_negated_risk_and_proposal_are_not_confused_with_confirmation(self):
        brief = build(
            'AI chips',
            headline('Nvidia denies claims it is pausing shipments to China'),
            headline('TSMC is considering a new semiconductor factory in Arizona'),
        )
        items = {row['title'].split()[0]: row for row in brief['items']}
        self.assertFalse(items['Nvidia']['challenge'])
        self.assertEqual(items['Nvidia']['event_stage'], 'Denial or clarification reported')
        self.assertEqual(items['TSMC']['event_stage'], 'Proposal or plan reported')

    def test_market_actions_win_over_analyst_prescriptions_and_valuation_tips(self):
        brief = build(
            'AI chips',
            headline('Nvidia should reset expectations and cut its guidance, analyst says'),
            headline('TSMC needs to lower guidance to win over investors'),
            headline('AMD trades at “less than 12 times next year’s” earnings. What’s priced in?'),
            headline('Broadcom at 20x earnings remains the best stock to buy'),
            headline('Nvidia is at 10 times next year’s” earnings'),
            headline('Nvidia stock price forecast: can buyers reclaim $125 before earnings?'),
            headline('Nvidia cuts revenue guidance, citing weaker demand for AI chips'),
        )
        self.assertEqual([item['title'] for item in brief['items']],
                         ['Nvidia cuts revenue guidance, citing weaker demand for AI chips'])
        self.assertEqual(brief['items'][0]['section'], 'challenge')

    def test_materially_equivalent_funding_amounts_group_but_distinct_deals_do_not(self):
        brief = build(
            'ai',
            headline('Aperture closes funding round at $3.5 billion valuation with backing from Nvidia'),
            headline('Nvidia backs Aperture’s funding round at $3.5B valuation'),
            headline('Nvidia backs Aperture’s funding round at $3.8B valuation'),
            headline('Nvidia backs Starlight’s funding round at $3.5B valuation'),
        )
        self.assertEqual(len(brief['items']), 3)
        combined = [row for row in brief['items'] if row['also_reported']]
        self.assertEqual(len(combined), 1)
        self.assertEqual(len(combined[0]['also_reported']), 1)
        self.assertIn('aperture', combined[0]['also_reported'][0]['title'].lower())

    def test_shipping_pause_rewrites_do_not_take_both_risk_slots(self):
        brief = build(
            'AI chips',
            headline('Nvidia reportedly pauses AI chip shipments to China'),
            headline('Nvidia halts China shipments of several AI chips that meet US export rules, sources say'),
            headline('Nvidia suspends AI chip shipments to France'),
        )
        self.assertEqual(len(brief['items']), 2)
        self.assertEqual(sum(bool(item['also_reported']) for item in brief['items']), 1)
        self.assertTrue(all(item['section'] == 'challenge' for item in brief['items']))

    def test_driving_approval_rewrites_group_only_same_issuer_region_and_milestone(self):
        brief = build(
            'EV & mobility',
            headline('Tesla self-driving system approved for whole of EU'),
            headline('Tesla (TSLA.US) wins Europe-wide approval for hands-free driving technology'),
            headline('Tesla gets China approval for assisted driving technology'),
            headline('Tesla seeks approval in EU for assisted driving', hours=3),
            headline('Waymo gets EU approval for autonomous driving'),
        )
        self.assertEqual(len(brief['items']), 4)
        combined = next(row for row in brief['items'] if row['also_reported'])
        self.assertEqual(len(combined['also_reported']), 1)
        self.assertEqual(combined['event_stage'], 'Approval reported')
        self.assertTrue(any('China' in row['title'] for row in brief['items']))
        self.assertTrue(any('seeks' in row['title'] for row in brief['items']))
        self.assertTrue(any('Waymo' in row['title'] for row in brief['items']))

    def test_earnings_print_dedup_does_not_merge_new_guidance_or_distinct_periods(self):
        brief = build(
            'Cloud & software',
            headline('Oracle posts record earnings and a $1 billion cash dividend', hours=1),
            headline('Oracle Q2 cloud revenue jumps 80% as capital spending rises'),
            headline('Oracle second-quarter earnings beat estimates; backlog falls'),
            headline('Oracle Q3 quarterly earnings fall'),
            headline('Oracle lowers guidance three days after reporting'),
            headline('Microsoft reports higher Q2 revenue from Azure'),
        )
        self.assertEqual(len(brief['items']), 4)
        combined = next(row for row in brief['items'] if row['also_reported'])
        self.assertEqual(len(combined['also_reported']), 2)
        self.assertTrue(any('Q3' in row['title'] for row in brief['items']))
        self.assertTrue(any('guidance three days' in row['title'] for row in brief['items']))
        self.assertTrue(any('Microsoft' in row['title'] for row in brief['items']))

    def test_previously_delivered_story_moves_to_background_next_day(self):
        story = headline('Nvidia cuts guidance for semiconductor shipments', hours=10)
        first_at = NOW - timedelta(hours=8)
        next_day = NOW + timedelta(hours=10)
        with tempfile.TemporaryDirectory() as directory:
            history = BriefHistory(directory)
            fetch = lambda _: [story]
            first = build_global_brief('AI chips', fetch=fetch, now=first_at, history=history)
            repeat = build_global_brief('AI chips', fetch=fetch, now=next_day, history=history)
        self.assertEqual(first['items'][0]['section'], 'challenge')
        self.assertEqual(repeat['items'][0]['change'], 'seen')
        self.assertEqual(repeat['items'][0]['section'], 'background')

    def test_source_health_distinguishes_failed_empty_and_stale(self):
        def fetch(query):
            if 'earnings' in query:
                return [headline('Cloud vendor raises funding', hours=24 * 15)]
            return offline(query)

        result = build_global_brief('cloud', fetch=fetch, now=NOW)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual([row['state'] for row in result['source_health']], ['stale', 'failed'])
        self.assertEqual(result['items'], [])
        self.assertEqual(build('Cloud & software')['status'], 'partial')
        self.assertEqual(build('Cloud & software')['source_health'][0]['state'], 'empty')
        result = build_global_brief('cloud', fetch=offline, now=NOW)
        self.assertEqual(result['status'], 'unavailable')
        self.assertFalse(result['cached'])

    def test_only_same_topic_saved_snapshot_survives_failed_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            history = BriefHistory(Path(directory))
            first = build('NVDA', headline('Nvidia quarterly earnings beat estimates'), history=history)
            retry = NOW + timedelta(hours=2)
            late = build_global_brief('Nvidia', fetch=offline, now=retry, history=history)
            separate = build_global_brief('Cloud & software', fetch=offline, now=retry, history=history)
            self.assertFalse(first['cached'])
            self.assertTrue(late['cached'])
            self.assertEqual(late['market'], 'global')
            self.assertEqual(late['status'], 'partial')
            self.assertEqual(late['cached_at'], first['fetched_at'])
            self.assertEqual(late['refresh_attempt_at'], retry.isoformat())
            self.assertEqual(late['items'], first['items'])
            self.assertEqual(late['source_health'][0]['state'], 'failed')
            self.assertIn('last saved brief', late['ranker_note'])
            self.assertEqual(separate['status'], 'unavailable')
            self.assertFalse(separate['cached'])
            self.assertEqual(separate['items'], [])

    def test_complete_relevant_empty_refresh_does_not_revive_old_brief(self):
        with tempfile.TemporaryDirectory() as directory:
            history = BriefHistory(directory)
            build('NVDA', headline('Nvidia quarterly earnings beat estimates'), history=history)
            next_time = NOW + timedelta(hours=2)
            newer = build_global_brief(
                'Nvidia', fetch=lambda _: [headline('Unrelated vendor reports earnings')],
                now=next_time, history=history,
            )
            failure = build_global_brief('NVDA', fetch=offline, now=next_time + timedelta(hours=2), history=history)
            self.assertEqual(newer['status'], 'live')
            self.assertFalse(newer['cached'])
            self.assertEqual(newer['items'], [])
            self.assertEqual(failure['status'], 'unavailable')
            self.assertEqual(failure['items'], [])


if __name__ == '__main__':
    unittest.main()

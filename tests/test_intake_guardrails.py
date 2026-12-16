"""Synthetic public-entry-point checks; no fixtures from either evaluation pool."""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from scripts.briefing import Headline, read_rss
from scripts.global_brief import build_global_brief

NOW = datetime(2026, 9, 15, 15, tzinfo=timezone.utc)
LEASE = 'North Harbor signs a ten-year lease for a 60 MW AI data center'
CUE = 'The tenant expects to deploy NVIDIA GPUs at this facility next year.'


def article(title=LEASE, summary='', slug='a', hours=1):
    return Headline(title, 'Example Wire', NOW - timedelta(hours=hours),
                    'https://news.example.org/' + slug, summary=summary)


def cards(topic, *rows):
    return build_global_brief(topic, now=NOW, fetch=lambda _: rows)['items']


def rss(description, *, aggregate=False):
    domain = 'news.google.com' if aggregate else 'news.example.org'
    source = 'Example Wire'
    body = f"""<rss><channel><item><title>{LEASE}</title>
        <source>{source}</source><pubDate>{format_datetime(NOW)}</pubDate>
        <link>https://{domain}/story</link><description><![CDATA[{description}]]></description>
        </item></channel></rss>"""
    with patch('scripts.briefing.urlopen', return_value=BytesIO(body.encode())) as fetch:
        row, = read_rss('https://' + domain + '/feed', domain, None if aggregate else source)
    fetch.assert_called_once()
    return row


class IntakeGuardrails(TestCase):
    def test_plain_lease_is_sector_only_until_supplier_is_named_in_evidence(self):
        self.assertTrue(cards('AI chips', article()))
        self.assertFalse(cards('NVDA', article()))
        self.assertFalse(cards('NVDA', article(summary='The computing campus will deploy AMD GPUs.')))
        self.assertFalse(cards('NVDA', article(summary='The tenant expects to deploy 8,000 GPUs.')))
        item, = cards('$NVDA', article(summary=CUE))
        self.assertEqual(item['title'], LEASE)
        self.assertEqual(item['match_basis'], 'summary')
        self.assertIn('NVIDIA', item['evidence_excerpt'])
        self.assertNotIn('Headline only', item['evidence_status'])
        self.assertNotRegex(item['event_stage'].lower(), r'delivered|shipment|revenue|purchase order')

    def test_real_publisher_summary_supports_a_match_but_google_related_links_do_not(self):
        row = rss('<p>' + CUE + '</p>')
        item, = cards('NVDA', row)
        self.assertIn('NVIDIA', item['evidence_excerpt'])
        self.assertNotIn('<', item['evidence_excerpt'])
        echo = rss('<a href="https://news.example.org/story">' + LEASE +
                   '</a><ul><li><a href="https://news.example.org/other">' + CUE +
                   '</a></li></ul>', aggregate=True)
        self.assertFalse(cards('NVDA', echo))

    def test_no_issuer_signal_from_unrelated_coverage_or_repeated_headline(self):
        for summary in (LEASE, 'Read more: NVIDIA GPUs power a different campus.',
                        'Related stories: NVIDIA GPUs set new performance records.'):
            with self.subTest(summary=summary):
                self.assertFalse(cards('NVDA', article(summary=summary)))

    def test_advice_or_promotion_does_not_become_a_signal_from_summary(self):
        for title in ('Sponsored: the best AI chip deals to buy today',
                      'Analysts expect a new AI chip lease next year',
                      'Nvidia stock price forecast: buy before the new lease?'):
            with self.subTest(title=title):
                for watch in ('NVDA', 'AI chips'):
                    self.assertFalse(cards(watch, article(title, CUE)))

    def test_duplicate_sources_do_not_turn_one_lease_into_two_events(self):
        items = cards('NVDA', article(summary=CUE), article(summary=CUE, slug='b'),
                      article(summary=CUE, slug='b'))
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0]['also_reported']), 1)

    def test_tentative_lease_is_not_a_reported_shipment_or_executed_contract(self):
        item, = cards('AI chips', article('CloudCo plans to lease space for an AI data center'))
        self.assertRegex(item['event_stage'].lower(), r'plan|propos|unconfirmed|tentative')
        self.assertFalse(item['challenge'])

    def test_widening_the_chip_watch_does_not_widen_unrelated_watches(self):
        for watch in ('EV & mobility', 'GM', 'Lithium recycling'):
            with self.subTest(watch=watch):
                self.assertFalse(cards(watch, article(summary=CUE)))

    def test_late_context_never_revives_stale_or_future_records(self):
        self.assertFalse(cards('NVDA', article(summary=CUE, hours=24*16),
                               article(summary=CUE, hours=-2, slug='b')))

    def test_an_unrelated_historical_or_boilerplate_mention_is_not_supplier_evidence(self):
        title = 'AMD wins a $90 million GPU contract from East Bay Cloud'
        for summary in (
            'The new site will deploy AMD hardware. Separately, NVIDIA reported earnings last year.',
            'AMD is the sole supplier. The company used NVIDIA systems in a different facility in 2022.',
            'NVIDIA: read more about last year’s GPU shipments. Subscribe to our free chip newsletter.',
            'About Example Wire: We cover AMD, NVIDIA, Intel and major chip manufacturers.',
            'This contract uses AMD GPUs, not NVIDIA GPUs.',
        ):
            with self.subTest(summary=summary):
                row = article(title, summary)
                self.assertFalse(cards('NVDA', row))
                self.assertTrue(cards('AI chips', row))

    def test_nvidia_must_be_visible_even_when_mentioned_late_in_the_summary(self):
        summary = ('The new data center will occupy a brownfield industrial site in the western '
                   'part of the state and is due to open in the summer of next year. ' + CUE)
        item, = cards('NVDA', article(summary=summary))
        self.assertIn('NVIDIA', item['evidence_excerpt'])
        self.assertLessEqual(len(item['evidence_excerpt'].split()), 20)

    def test_plan_and_denial_are_not_reprints_of_a_signed_deal(self):
        rows = [article(f'North Harbor {stage} a contract for 60 MW of NVIDIA GPU capacity '
                        'for River Park project in Raleigh', slug=str(i), hours=i + 1)
                for i, stage in enumerate(('signs', 'plans to sign', 'denies signing'))]
        items = cards('NVDA', *rows)
        self.assertEqual(len(items), 3)
        self.assertEqual(len({i['event_stage'] for i in items}), 3)
        self.assertFalse(any(i['also_reported'] for i in items))

    def test_negative_issuer_context_does_not_create_a_supplier_match(self):
        for summary in ('No NVIDIA GPUs will be used.',
                        'NVIDIA GPUs won’t be installed at the new facility.',
                        'NVIDIA GPUs have never been used at this facility.',
                        'This transaction excludes NVIDIA hardware.',
                        'There is no plan to install NVIDIA GPUs at this facility.',
                        'Company profile: The operator sells NVIDIA systems to customers.',
                        'AMD competes with NVIDIA GPUs around the world.'):
            with self.subTest(summary=summary):
                self.assertFalse(cards('NVDA', article(summary=summary)))

    def test_not_signed_is_not_a_lease_signing(self):
        for phrase in ('not signed', 'not yet signed', 'has not been signed'):
            title = 'North Harbor GPU lease announced but ' + phrase
            with self.subTest(title=title):
                items = cards('AI chips', article(title, CUE))
                self.assertFalse(any(row['event_stage'] == 'Lease signing reported' for row in items))

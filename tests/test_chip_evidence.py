"""Source integrity and ingestion tests for the English semiconductor watches."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.briefing import Headline, feed_summary
from scripts.global_brief import build_global_brief

NOW = datetime(2026, 10, 1, 15, tzinfo=timezone.utc)


def story(title, summary='', url='https://publisher.example/item'):
    return Headline(title, 'Example News', NOW, url, summary=summary)


def items(*articles, topic='NVDA'):
    return build_global_brief(topic, now=NOW, fetch=lambda query: articles)['items']


class ChipEvidenceTests(unittest.TestCase):
    def test_lease_keeps_event_and_supplier_evidence_separate(self):
        title = 'Compute operator signs a nine-year AI data center lease'
        self.assertTrue(items(story(title), topic='AI chips'))
        self.assertFalse(items(story(title)))
        row = story(title, 'The tenant expects to run its models on NVIDIA systems.')
        card, = items(row)
        self.assertEqual(card['title'], title)
        self.assertEqual(card['match_basis'], 'summary')
        self.assertIn('NVIDIA', card['evidence_excerpt'])
        self.assertIn('not a chipmaker sale', card['impact'])
        self.assertIn('Lease signing', card['event_stage'])

    def test_specific_accelerators_require_context_and_show_inference(self):
        self.assertFalse(items(story('Transit operator signs B300 lease')))
        card, = items(story('Cloud tenant signs agreement for B300 GPU servers'))
        self.assertEqual(card['vendor_product'], 'B300')
        self.assertIn('inferred', card['evidence_status'])
        self.assertEqual(card['match_basis'], 'headline')
        self.assertFalse(items(story('Cloud tenant signs GPU hosting agreement')))

    def test_summary_alone_cannot_create_unsupported_supplier_links(self):
        title = 'Cloud company signs a 10 MW AI data center lease'
        for description in ('The company has never used NVIDIA GPUs.',
                            'No NVIDIA GPUs will be used at the site.',
                            'NVIDIA GPUs won’t be installed at the location.',
                            'Its new hardware competes with NVIDIA GPUs.',
                            'The cloud company remains a rival of NVIDIA.',
                            'Related news: the tenant will use NVIDIA GPUs.',
                            'This lease would use AMD instead of NVIDIA systems.'):
            with self.subTest(description=description):
                self.assertFalse(items(story(title, description)))
        self.assertFalse(items(story(title, 'Tenant will deploy NVIDIA systems.',
                                     'https://news.google.com/rss/articles/x')))

    def test_html_fields_and_adjoining_links_are_not_evidence(self):
        text = ('<p>Power and water services contracted.</p><script>NVIDIA GPUs</script>'
                '<a href="https://example.org/">Related NVIDIA GPU deployment</a>'
                '<img alt="NVIDIA GPUs" src="https://example.org/no.jpg">')
        self.assertEqual(feed_summary(text, 'Site prepares new lease'), 'Power and water services contracted.')

    def test_credits_and_unsigned_plans_are_not_orders_or_signed_leases(self):
        title = 'Distributor plans to reduce Nvidia purchase-credit guarantee'
        card, = items(story(title))
        self.assertIn('plan', card['event_stage'])
        self.assertIn('not a purchase', card['next_check'])
        card, = items(story('Cloud tenant NVIDIA GPU lease: announced but not signed by vendor'))
        self.assertNotIn('signing', card['event_stage'])
        self.assertFalse(card['challenge'])

    def test_negated_and_planned_contracts_do_not_merge_into_a_reported_commitment(self):
        titles = [f'Hill Harbor {verb} a contract for 70 MW of NVIDIA GPU capacity at Canyon Park in Texas'
                  for verb in ('signs', 'plans to sign', 'denies signing')]
        cards = items(*(story(title, url=f'https://publisher.example/{i}') for i, title in enumerate(titles)))
        self.assertEqual(len(cards), 3)
        self.assertTrue(all(not card['also_reported'] for card in cards))

    def test_bounded_live_discovery_is_scoped_and_failures_isolated(self):
        def fetch(url, host, publisher=None):
            if host == 'nvidia.com':
                raise RuntimeError('Issuer feed unreachable')
            if host == 'datacenterknowledge.com':
                return [story('Tenant signs a long 70 MW AI data center lease',
                              'The computing cluster will run on NVIDIA GPUs.')]
            return []
        with patch('scripts.global_brief.read_rss', side_effect=fetch) as read:
            brief = build_global_brief('NVDA', now=NOW)
            self.assertEqual(brief['status'], 'partial')
            self.assertEqual(read.call_count, 8)
            self.assertEqual(brief['items'][0]['match_basis'], 'summary')
            self.assertTrue(any('lease' in call.args[0] for call in read.call_args_list))
            read.reset_mock()
            brief = build_global_brief('EV & mobility', now=NOW)
            self.assertEqual(read.call_count, 5)
            self.assertFalse(brief['items'])

    def test_reported_sales_and_hardware_prices_are_not_stock_prices(self):
        self.assertTrue(items(story('NVIDIA data center sales jumped 36%')))
        self.assertTrue(items(story('NVIDIA lowers chip prices by 15%')))
        self.assertFalse(items(story('NVIDIA share prices fall by 15%')))

    def test_derivatives_and_analyst_tips_do_not_count_as_company_news(self):
        for title in ('Nvidia futures volume rises before earnings',
                      'Nvidia options trading jumps after earnings',
                      'Analysts expect Nvidia to sign a new lease'):
            self.assertFalse(items(story(title)))


if __name__ == '__main__':
    unittest.main()

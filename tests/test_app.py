import unittest

from scripts.app import Ranker, parse_articles


class AppTests(unittest.TestCase):
    def setUp(self):
        self.ranker = Ranker(None, None)

    def rank(self, query, content):
        return self.ranker.rank({
            'query': query, 'content': content, 'format': 'lines', 'method': 'tfidf', 'top_k': 5,
        })

    def test_ticker_alias_finds_company_news_and_omits_zero_scores(self):
        result = self.rank('$tsla', 'A bakery expands\nTesla delays deliveries')
        self.assertEqual(result['total'], 2)
        self.assertEqual([row['text'] for row in result['results']], ['Tesla delays deliveries'])

    def test_absent_keyword_gives_empty_queue(self):
        result = self.rank('UnknownTicker', 'A bakery expands\nA restaurant opens')
        self.assertEqual(result, {'total': 2, 'results': []})

    def test_bad_urls_are_ignored_and_duplicates_keep_an_available_source(self):
        data = ('headline,url\nTesla delays deliveries,http://[broken\n'
                'TESLA DELAYS DELIVERIES,https://example.org/story\n'
                'Second headline,https://example.org:not-a-port/story')
        self.assertEqual(parse_articles(data, 'csv'), [
            {'text': 'Tesla delays deliveries', 'url': 'https://example.org/story'},
            {'text': 'Second headline', 'url': ''},
        ])


if __name__ == '__main__':
    unittest.main()

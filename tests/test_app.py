import json
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

from scripts.app import Ranker, build_handler, parse_articles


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


class BriefLanguageTests(unittest.TestCase):
    def setUp(self):
        def response(language):
            return lambda topic: {'status': 'live', 'topic': topic, 'stub': language}

        handler = build_handler(None, response('zh'), english_briefing=response('en'), history=False)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()

        def stop():
            self.server.shutdown()
            thread.join(2)
            self.server.server_close()

        self.addCleanup(stop)

    def get(self, query):
        url = f'http://127.0.0.1:{self.server.server_port}/brief?{query}'
        with urlopen(url, timeout=3) as response:
            return json.load(response)

    def test_english_and_chinese_route_independently(self):
        english = self.get('lang=en')
        self.assertEqual((english['topic'], english['stub'], english['language']),
                         ('AI & technology', 'en', 'en'))
        chinese = self.get('lang=zh')
        self.assertEqual((chinese['stub'], chinese['language']), ('zh', 'zh'))
        self.assertEqual(self.get('topic=AIoT'), {**chinese, 'topic': 'AIoT'})
        self.assertEqual(self.get('lang=en&topic=Cloud%20%26%20software')['topic'], 'Cloud & software')

    def test_invalid_locale_does_not_call_a_feed(self):
        with self.assertRaises(HTTPError) as result:
            self.get('lang=fr')
        self.assertEqual(result.exception.code, 400)


if __name__ == '__main__':
    unittest.main()

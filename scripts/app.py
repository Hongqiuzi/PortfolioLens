"""Serve the local PortfolioLens review interface on the loopback address."""
import argparse
import csv
import io
import json
import webbrowser
from datetime import timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from scripts.brief_history import BriefHistory
from scripts.briefing import DEFAULT_TOPIC, build_brief
from scripts.dataset import ROOT, expand_company_query
from scripts.experiment import DEFAULT_CHECKPOINT
from scripts.global_brief import GLOBAL_DEFAULT_TOPIC, build_global_brief
from scripts.market_model import MarketRanker
from scripts.rank import lexical_scores

MAX_BYTES = 2_000_000
MAX_ARTICLES = 1000
METHODS = ('tfidf', 'pretrained', 'finetuned')
STATIC = {
    '/': ('web/brief.html', 'text/html; charset=utf-8'),
    '/review': ('web/index.html', 'text/html; charset=utf-8'),
    '/brief.js': ('web/brief.js', 'text/javascript; charset=utf-8'),
    '/brief.css': ('web/brief.css', 'text/css; charset=utf-8'),
    '/app.js': ('web/app.js', 'text/javascript; charset=utf-8'),
    '/style.css': ('web/style.css', 'text/css; charset=utf-8'),
    '/demo.csv': ('data/demo.csv', 'text/csv; charset=utf-8'),
}


def source_url(value):
    try:
        source = urlsplit(value)
        if source.scheme in {'https', 'http'} and source.hostname:
            _ = source.port  # Validate an optional port.
            return value
    except ValueError:
        pass
    return ''


def parse_articles(content, input_format):
    if input_format == 'csv':
        reader = csv.DictReader(io.StringIO(content.lstrip('\ufeff'), newline=''), strict=True)
        fields = {field.strip().casefold(): field for field in reader.fieldnames or ()}
        text_key = next((fields[key] for key in ('text', 'headline', 'title') if key in fields), None)
        if not text_key:
            raise ValueError('The CSV needs a text, headline, or title column.')
        url_key = fields.get('url')
        rows = ((row.get(text_key) or '', (row.get(url_key) or '') if url_key else '') for row in reader)
    elif input_format == 'lines':
        rows = ((line, '') for line in content.splitlines())
    else:
        raise ValueError('Choose one headline per line or CSV input.')
    articles = {}
    for text, url in rows:
        text, url = text.strip(), url.strip()
        key = ' '.join(text.casefold().split())
        if not key:
            continue
        link = source_url(url)
        article = articles.setdefault(key, {'text': text, 'url': link})
        if not article['url']:
            article['url'] = link
        if len(articles) > MAX_ARTICLES:
            raise ValueError(f'Use at most {MAX_ARTICLES:,} unique headlines or excerpts at a time.')
    if not articles:
        raise ValueError('Add at least one headline or excerpt.')
    return list(articles.values())


class Ranker:
    def __init__(self, base_model, checkpoint):
        self.base_model = base_model
        self.checkpoint = checkpoint
        self.encoders = {}
        self.lock = Lock()

    def score(self, method, query, texts):
        if method == 'tfidf':
            return lexical_scores(query, texts)
        with self.lock:
            if method not in self.encoders:
                if method == 'finetuned' and not self.checkpoint.is_file():
                    raise ValueError('Run the training command in the README to create the fine-tuned checkpoint.')
                try:
                    import torch

                    from scripts.encoder import Encoder
                except ImportError as error:
                    raise ValueError('Run uv sync --extra experiment to enable MiniLM.') from error
                torch.set_num_threads(4)
                encoder = Encoder(self.base_model)
                if method == 'finetuned':
                    encoder.load_fine_tuning(self.checkpoint)
                self.encoders[method] = encoder
            encoder = self.encoders[method]
            vectors = encoder.embeddings([query, *texts])
            return vectors[1:] @ vectors[0]

    def rank(self, payload):
        if not isinstance(payload, dict):
            raise ValueError('Send a JSON object with a query and headline content.')
        query = payload.get('query')
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 250:
            raise ValueError('Enter a company name or ticker of up to 250 characters.')
        content = payload.get('content')
        if not isinstance(content, str):
            raise ValueError('Provide headlines as text or CSV.')
        method, top_k = payload.get('method'), payload.get('top_k')
        if method not in METHODS:
            raise ValueError('Choose one of the listed models.')
        if type(top_k) is not int or not 1 <= top_k <= 100:
            raise ValueError('Choose a result count between 1 and 100.')
        articles = parse_articles(content, payload.get('format'))
        company_query = expand_company_query(query.strip())
        scores = self.score(method, company_query, [article['text'] for article in articles])
        matches = [(article, float(score)) for article, score in zip(articles, scores)
                   if method != 'tfidf' or score > 0]
        matches.sort(key=lambda pair: -pair[1])
        return {
            'total': len(articles),
            'results': [{**article, 'score': score} for article, score in matches[:top_k]],
        }


def build_handler(ranker, briefing=None, *, english_briefing=None, rules_only=False, history=True):
    if briefing is None:
        market_ranker = None if rules_only else MarketRanker()
        history_store = BriefHistory() if history else None

        def briefing(topic):
            return build_brief(topic, model=market_ranker, history=history_store)

    if english_briefing is None:
        # Keep English use separate from existing Chinese topic history.
        english_history = BriefHistory(BriefHistory().directory / 'en', day_zone=timezone.utc) if history else None

        def english_briefing(topic):
            return build_global_brief(topic, history=english_history)

    class Handler(BaseHTTPRequestHandler):
        def send_bytes(self, status, payload, content_type):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            try:
                self.end_headers()
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                # Switching topics may cancel the previous request before its feeds return.
                self.close_connection = True

        def send_json(self, status, value):
            self.send_bytes(status, json.dumps(value, allow_nan=False).encode(), 'application/json')

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == '/brief':
                try:
                    query = parse_qs(url.query, keep_blank_values=True, max_num_fields=16)
                    language = query.get('lang', ['zh'])[0]
                    if language not in {'en', 'zh'}:
                        raise ValueError('Choose lang=en or lang=zh.')
                    default_topic = GLOBAL_DEFAULT_TOPIC if language == 'en' else DEFAULT_TOPIC
                    topic = query.get('topic', [default_topic])[0]
                    fetch_brief = english_briefing if language == 'en' else briefing
                    result = {**fetch_brief(topic), 'language': language}
                except ValueError as error:
                    self.send_json(HTTPStatus.BAD_REQUEST, {'error': str(error)})
                    return
                status = HTTPStatus.SERVICE_UNAVAILABLE if result['status'] == 'unavailable' else HTTPStatus.OK
                self.send_json(status, result)
                return
            resource = STATIC.get(url.path)
            if resource is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            path, mime = resource
            self.send_bytes(HTTPStatus.OK, (ROOT / path).read_bytes(), mime)

        def do_POST(self):
            if self.path != '/rank':
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            if self.headers.get_content_type() != 'application/json':
                self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {'error': 'Send headlines as JSON.'})
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= MAX_BYTES:
                    self.send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {'error': 'Input must be smaller than 2 MB.'})
                    return
                payload = json.loads(self.rfile.read(length))
                result = ranker.rank(payload)
            except (ValueError, csv.Error) as error:
                self.send_json(HTTPStatus.BAD_REQUEST, {'error': str(error)})
                return
            except (OSError, RuntimeError) as error:
                self.log_error('%s', error)
                self.send_json(HTTPStatus.SERVICE_UNAVAILABLE,
                               {'error': 'The model could not load. Check the terminal or use TF-IDF.'})
                return
            self.send_json(HTTPStatus.OK, result)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--open-browser', action='store_true', help='Open the brief after the server binds.')
    mapping = parser.add_mutually_exclusive_group()
    mapping.add_argument('--rules-only', action='store_true', help='Use lightweight Chinese rules (the default).')
    mapping.add_argument('--with-bge', action='store_true', help='Enable the experimental BGE Chinese title ranker.')
    parser.add_argument('--no-history', action='store_true', help='Disable local brief snapshots and event history.')
    parser.add_argument('--base-model', type=Path)
    parser.add_argument('--checkpoint', type=Path, default=DEFAULT_CHECKPOINT)
    args = parser.parse_args()
    ranker = Ranker(args.base_model, args.checkpoint)
    handler = build_handler(ranker, rules_only=not args.with_bge, history=not args.no_history)
    with ThreadingHTTPServer(('127.0.0.1', args.port), handler) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'PortfolioLens running at {url}', flush=True)
        if args.open_browser and not webbrowser.open_new_tab(url):
            print(f'Open {url} in your browser.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()

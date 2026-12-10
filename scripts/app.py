"""Serve the local PortfolioLens review interface on the loopback address."""
import argparse
import csv
import io
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from scripts.dataset import ROOT
from scripts.experiment import DEFAULT_CHECKPOINT
from scripts.rank import lexical_scores

MAX_BYTES = 2_000_000
MAX_ARTICLES = 1000
METHODS = ('tfidf', 'pretrained', 'finetuned')
STATIC = {
    '/': ('web/index.html', 'text/html; charset=utf-8'),
    '/app.js': ('web/app.js', 'text/javascript; charset=utf-8'),
    '/style.css': ('web/style.css', 'text/css; charset=utf-8'),
    '/demo.csv': ('data/demo.csv', 'text/csv; charset=utf-8'),
}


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
    articles = []
    seen = set()
    for text, url in rows:
        text, url = text.strip(), url.strip()
        key = ' '.join(text.casefold().split())
        if not key or key in seen:
            continue
        seen.add(key)
        source = urlsplit(url)
        articles.append({'text': text, 'url': url if source.scheme in {'https', 'http'} and source.netloc else ''})
        if len(articles) > MAX_ARTICLES:
            raise ValueError(f'Use at most {MAX_ARTICLES:,} unique headlines or excerpts at a time.')
    if not articles:
        raise ValueError('Add at least one headline or excerpt.')
    return articles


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
        scores = self.score(method, query.strip(), [article['text'] for article in articles])
        ranked = sorted(zip(articles, map(float, scores)), key=lambda pair: -pair[1])
        return {
            'total': len(articles),
            'results': [{**article, 'score': score} for article, score in ranked[:top_k]],
        }


def build_handler(ranker):
    class Handler(BaseHTTPRequestHandler):
        def send_bytes(self, status, payload, content_type):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(payload)

        def send_json(self, status, value):
            self.send_bytes(status, json.dumps(value, allow_nan=False).encode(), 'application/json')

        def do_GET(self):
            resource = STATIC.get(urlsplit(self.path).path)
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
    parser.add_argument('--base-model', type=Path)
    parser.add_argument('--checkpoint', type=Path, default=DEFAULT_CHECKPOINT)
    args = parser.parse_args()
    ranker = Ranker(args.base_model, args.checkpoint)
    with ThreadingHTTPServer(('127.0.0.1', args.port), build_handler(ranker)) as server:
        print(f'PortfolioLens running at http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()

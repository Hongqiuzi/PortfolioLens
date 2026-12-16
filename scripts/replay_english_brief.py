"""Replay the English product on a closed, unlabeled headline pool, not on a live feed.

Usage: python -m scripts.replay_english_brief INPUT.jsonl --check FROZEN.json
All rows in the same New York day go to both watches. No other dates, web
requests, direct-feed bonus, stored history, model weights, or labels are used.
"""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path

from scripts import dataset
from scripts._baseline_5cd3483 import briefing, global_brief as app


def _offline_only(*args, **kwargs):
    raise AssertionError('A frozen replay must never fetch a live feed.')


# The archive is byte-identical to the original, including its absolute import
# from scripts.briefing. Only rebind that interface in the private snapshot.
app.FEED_URL, app.Headline, app.read_rss = briefing.FEED_URL, briefing.Headline, _offline_only


BASELINE = '5cd3483a93fdece96102c83f54b767d3f5afc9a2'
# CRLF checkouts normalize to LF. Do not silently substitute a later set of rules.
HASHES = {
    'global_brief.py': 'b942598abecb75ba89d33e28b2bffd6d2220a574f62df1821035f257c00e5d02',
    'briefing.py': 'bc02a377aa80a539aaf205aa4bf4637fae4ed55c6bc651cb63aafed1421ca847',
    'dataset.py': '85c2467a6b85ca4c92deebc0d7840a9eb1fad6e3d05f414029ab288b072c321b',
}
TOPICS = ('NVDA', 'AI chips')
DAYS = ('2026-12-10', '2026-12-11', '2026-12-14')
# New York in December 2026. Avoid an extra tzdata dependency on Windows.
ET = timezone(timedelta(hours=-5))
FIELDS = {'id', 'title', 'publisher', 'url', 'published_at'}


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def check_sources():
    for module in (app, briefing, dataset):
        path = Path(module.__file__)
        if HASHES.get(path.name) != digest(path):
            raise RuntimeError(f'{path.name} differs from {BASELINE}. Use the frozen product revision.')


def read_inputs(path):
    """Forbid label-bearing columns or ambiguous joins between returned URLs and input IDs."""
    by_day = {day: {} for day in DAYS}
    ids, urls = set(), set()
    for line in path.read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        if set(row) != FIELDS or not all(isinstance(v, str) and v.strip() for v in row.values()):
            raise ValueError('Expected only nonempty id, title, publisher, url, published_at strings.')
        key = row['id']
        url = app._url(row['url'])
        if not url or url in urls or key in ids:
            raise ValueError(f'{key}: each input must have a unique ID and canonical HTTPS link.')
        ids.add(key)
        urls.add(url)
        stamp = row['published_at']
        if len(stamp) == 10:
            day = date.fromisoformat(stamp).isoformat()
            published = None  # Only use when the exact ET calendar day is established.
        else:
            published = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
            if published.tzinfo is None:
                raise ValueError(f'{key}: published_at needs a UTC offset.')
            day = published.astimezone(ET).date().isoformat()
        if day not in by_day:
            raise ValueError(f'{key}: outside the preselected ET dates.')
        by_day[day][key] = (row, published)
    return by_day


def replay_day(rows, day, topic, clock='midpoint', *, engine=app, summaries=None):
    if summaries and engine is app:
        raise ValueError('The frozen baseline is title-only.')
    start = datetime.combine(date.fromisoformat(day), time.min, ET)
    end = start + timedelta(days=1)
    now = end.astimezone(timezone.utc)
    clocks = {'start': start, 'midpoint': start + timedelta(hours=12),
              'end': end - timedelta(seconds=1), 'timed_only': None}
    inputs = {}
    for key, (row, published) in sorted(rows.items()):
        stamp = published or clocks[clock]
        if stamp is None:
            continue
        if not start <= stamp < end:
            raise ValueError(f'{key}: published outside the replay day.')
        extra = {'summary': summaries[key]} if summaries and key in summaries else {}
        inputs[key] = engine.Headline(row['title'], row['publisher'], stamp, row['url'], published is None, **extra)

    # Inject under exactly one aggregator channel: the app normally queries two.
    # This tests the production title gate, deduplication, scoring and section
    # ordering, not whether a headline would have been found in the first place.
    watch = engine.watch_topic(topic)
    first, _ = engine._queries(watch)
    brief = engine.build_global_brief(topic, now=now, fetch=lambda q: list(inputs.values()) if q == first else [])
    if brief['seen'] != len(inputs) or any(item['section'] == 'background' for item in brief['items']):
        raise RuntimeError('Replay lost a URL or unexpectedly included a collapsed background card.')

    # The product output above, not a reconstructed score sort, defines the display.
    by_url = {engine._url(h.url): key for key, h in inputs.items()}
    matches = {key: match for key, h in inputs.items()
               if (match := engine._candidate(h, watch, now, direct=False))}
    leads = engine._dedupe(list(matches.values()))
    if engine._select(leads, now) != brief['items']:
        raise RuntimeError('Trace disagrees with production selection.')
    cards = [{'slot': n, 'id': by_url[item['url']], 'section': item['section'],
              'also_reported_ids': [by_url[ref['url']] for ref in item['also_reported']]}
             for n, item in enumerate(brief['items'], 1)]

    def recent(keys):
        return sorted(keys, key=lambda key: (-inputs[key].published.timestamp(), key))[:5]

    deduped = [by_url[lead['url']] for lead in leads]
    return {
        'day': day, 'topic': topic, 'as_of': end.isoformat(),
        'raw_ids': list(inputs), 'screened_ids': list(matches), 'deduped_ids': deduped,
        'shown_ids': [card['id'] for card in cards],
        'chronological_ids': recent(inputs),
        'screened_chronological_ids': recent(matches),
        'deduped_chronological_ids': recent(deduped),
        'cards': cards,
        'scores': {key: round(match[0], 8) for key, match in matches.items()},
        'date_only_ids': [key for key, h in inputs.items() if h.date_only],
    }


def replay(path):
    check_sources()
    by_day = read_inputs(path)
    runs = []
    for topic in TOPICS:
        for day, rows in by_day.items():
            run = replay_day(rows, day, topic)
            if run['date_only_ids']:
                # Joint clock shifts, not exhaustive bounds on every possible time.
                run['time_sensitivity'] = {c: replay_day(rows, day, topic, c)
                                           for c in ('start', 'end', 'timed_only')}
            runs.append(run)
    return {
        'baseline': BASELINE, 'source_sha256': HASHES, 'input_sha256': digest(path),
        'scope': 'Closed retrospective ET-day replay; no live retrieval, direct bonus or history.',
        'time': 'New York [00:00, next 00:00). Verified day-only rows, if any, use noon ET.',
        'chronology': 'First five by newest timestamp then ascending ID, on raw, screened, and deduped leads.',
        'runs': runs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', type=Path)
    mode.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = replay(args.input)
    if args.check:
        if result != json.loads(args.check.read_text(encoding='utf-8')):
            parser.error('Replay differs from frozen results.')
        print(f'Verified {len(result["runs"])} watch-days at {BASELINE}.')
    else:
        text = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
        if args.output:
            args.output.write_text(text, encoding='utf-8', newline='\n')
        else:
            print(text, end='')


if __name__ == '__main__':
    main()

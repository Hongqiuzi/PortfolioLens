"""Replay a frozen, curated China event benchmark; never fetch live news.

The CSV is an editorial sample, not the output of historical RSS queries. Reuse
one screened event pool for the ranking ablations. Keep exclusions and the
prefilter ceiling visible rather than giving ranking credit for recall we never
measured. Only the optional BGE weights download needs network access.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import mean
from urllib.parse import urlsplit

from scripts import briefing, market_model
from scripts.market_model import MODEL, REVISION, MarketRanker

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVENTS = ROOT / 'data/china_eval_events.csv'
REQUIRED = {'snapshot_at', 'event_id', 'headline', 'published_at', 'source_url',
            'label', 'risk_relevant', 'rationale'}
SIGNAL_WEIGHT = 15.0
MARGIN_FLOOR = -0.065
KNOWN_EXAMPLES = {'hikrobot-spin-off-withdrawal-20261211', 'pboc-ai-financing-20261203'}
CHRONO = 'chronology'
RULES = 'rules'
BGE = 'rules_plus_bge'
FLOOR = 'rules_plus_bge_floor'
PROTOCOL = 'curated-unique-events-v1'


@dataclass(frozen=True)
class Event:
    snapshot: datetime
    id: str
    headline: str
    published: datetime
    day_only: bool
    url: str
    source: str
    label: int
    risk: bool


@dataclass(frozen=True)
class Signals:
    direct: int
    strength: int
    source: int
    published: datetime


def timestamp(value):
    """Interpret bare dates as the end of that day in Beijing; retain precision."""
    day_only = re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) is not None
    if day_only:
        return datetime.combine(date.fromisoformat(value), time.max, briefing.CHINA_TIME), True
    dt = datetime.fromisoformat(value.removesuffix('Z') + '+00:00' if value.endswith('Z') else value)
    if dt.utcoffset() is None:
        raise ValueError('timestamps must include a timezone or be YYYY-MM-DD')
    return dt.astimezone(briefing.CHINA_TIME), False


def parse_events(data):
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''))
    fields = reader.fieldnames or []
    if not REQUIRED.issubset(fields) or len(set(fields)) != len(fields):
        raise ValueError('CSV needs unique headers including: ' + ', '.join(sorted(REQUIRED)))
    events = []
    ids = set()
    for row in reader:
        try:
            if None in row or any(v is None for v in row.values()):
                raise ValueError('wrong number of columns')
            row = {name: value.strip() for name, value in row.items()}
            missing = sorted(name for name in REQUIRED if not row[name])
            if missing:
                raise ValueError('empty fields: ' + ', '.join(missing))
            event_id = row['event_id']
            if event_id in ids:
                raise ValueError(f'duplicate event ID {event_id}')
            snapshot, _ = timestamp(row['snapshot_at'])
            published, day_only = timestamp(row['published_at'])
            if published > snapshot:
                raise ValueError(f'{event_id} was published after its snapshot')
            url = urlsplit(row['source_url'])
            if url.scheme not in {'http', 'https'} or not url.hostname:
                raise ValueError('source_url must be an HTTP(S) evidence link')
            if row['label'] not in {'0', '1', '2'} or row['risk_relevant'] not in {'0', '1'}:
                raise ValueError('label must be 0–2 and risk_relevant must be 0 or 1')
            label, risk = int(row['label']), row['risk_relevant'] == '1'
            if risk and label != 2:
                raise ValueError('a thesis-challenging event must be labeled 2')
            ids.add(event_id)
            events.append(Event(snapshot, event_id, row['headline'], published, day_only,
                                row['source_url'], row.get('source') or url.hostname, label, risk))
        except ValueError as error:
            raise ValueError(f'CSV line {reader.line_num}: {error}') from error
    if not events:
        raise ValueError('the event CSV is empty')
    return events


def tie_id(event_id):
    """Break exact ties independently of the label, input order and ID naming."""
    return hashlib.sha256(event_id.encode('utf-8')).digest()


def freeze(snapshot, events, topic):
    """Screen once, without labels or model scores; exclude tuned cases entirely."""
    display, channels = briefing.watch_channels(topic)
    aiot = display in {briefing.DEFAULT_TOPIC, briefing.AIOT_TOPIC}
    accepted, shortlist, known, screened = [], {}, [], {}
    for event in events:
        if event.published < snapshot - timedelta(days=briefing.DAYS):
            screened[event.id] = 'outside_retrieval_window'
            continue
        item = briefing.Headline(event.headline, event.source, event.published, event.url)
        matched = [details for channel in channels if (details := briefing.story_details(item, channel, aiot))]
        if any(key in KNOWN_EXAMPLES for _, _, key in matched):
            known.append(event.id)
            continue
        if not matched:
            screened[event.id] = 'no_matching_rules'
            continue
        _, (direct, strength, source_rank, _), _ = max(matched, key=lambda row: row[1])
        accepted.append((event, direct, strength, source_rank))
    no_time = {event.published.date() for event, *_ in accepted if event.day_only}
    for event, direct, strength, source_rank in accepted:
        published = event.published
        if published.date() in no_time:
            # Some records lack times. Treat the entire day as tied instead of
            # promoting unknown publication times above known same-day ones.
            published = min(datetime.combine(published.date(), time.max, briefing.CHINA_TIME), snapshot)
        shortlist[event.id] = Signals(direct, strength, source_rank, published)
    return shortlist, sorted(known), screened


def priority(signal, snapshot, margin=0.0):
    age = max(0.0, (snapshot - signal.published).total_seconds() / 86400)
    return signal.strength + 0.5 * signal.direct + max(0.0, 1 - age / 7) + SIGNAL_WEIGHT * margin


def rank(snapshot, frozen, method, margins=None):
    if method == CHRONO:
        return sorted(frozen, key=lambda rid: (-frozen[rid].published.timestamp(), tie_id(rid)))
    if method not in {RULES, BGE, FLOOR}:
        raise ValueError(f'unknown ranking method: {method}')
    if method != RULES and margins is None:
        raise ValueError('BGE ranking requires real margins')
    retained = [rid for rid in frozen if method != FLOOR or margins[rid] >= MARGIN_FLOOR]
    return sorted(retained, key=lambda rid: (
        -priority(frozen[rid], snapshot, 0.0 if method == RULES else margins[rid]),
        -frozen[rid].source, -frozen[rid].published.timestamp(), tie_id(rid)
    ))


def dcg(labels):
    return sum((2 ** label - 1) / math.log2(position + 2) for position, label in enumerate(labels))


def at_k(rank_ids, ground_truth, frozen, k):
    """Score on all judged events and separately conditional on prefilter passage."""
    top = rank_ids[:k]
    labels = [ground_truth[eid].label for eid in top]
    hits = labels.count(2)
    risk_count = sum(event.risk for event in ground_truth.values())
    risk_hits = sum(ground_truth[eid].risk for eid in top)
    achieved = dcg(labels)
    ideal = dcg(sorted((event.label for event in ground_truth.values()), reverse=True)[:k])
    ideal_screened = dcg(sorted((ground_truth[eid].label for eid in frozen), reverse=True)[:k])
    important = sum(event.label == 2 for event in ground_truth.values())
    return {
        'displayed': len(top), 'important_hits': hits, 'challenging_hits': risk_hits,
        'precision_at_k': hits / k,
        'precision_ceiling_at_k': min(important, k) / k,
        'precision_when_shown': hits / len(top) if top else None,
        'ndcg_at_k': achieved / ideal if ideal else None,
        'ndcg_after_rule_screen_at_k': achieved / ideal_screened if ideal_screened else None,
        'important_recall_at_k': hits / important if important else None,
        'challenge_recall_at_k': risk_hits / risk_count if risk_count else None,
        'challenge_covered_at_k': int(risk_hits > 0) if risk_count else None,
    }


def macro(rows):
    output = {}
    for field in rows[0] if rows else ():
        values = [row[field] for row in rows if row[field] is not None]
        output[field] = round(mean(values), 6) if values else None
    return output


def eval_events(events, topic, k=5, model=None):
    if k < 1:
        raise ValueError('k must be positive')
    groups = defaultdict(list)
    for event in events:
        groups[event.snapshot].append(event)
    methods = [CHRONO, RULES]
    prepared = {}
    for snapshot, pool in sorted(groups.items()):
        frozen, known, screened = freeze(snapshot, pool, topic)
        truth = {event.id: event for event in pool if event.id not in known}
        prepared[snapshot] = (frozen, known, screened, truth)
    headlines_for_model = {eid: truth[eid].headline for frozen, _, _, truth in prepared.values() for eid in frozen}
    model_status = 'not_requested'
    model_error = None
    margins = {}
    if model is not None:
        if not headlines_for_model:
            model_status = 'no_eligible_events'
        else:
            model_ids = sorted(headlines_for_model)
            try:
                raw_margins = model.margins([headlines_for_model[eid] for eid in model_ids])
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                model_status, model_error = 'unavailable', type(error).__name__
            else:
                margins = dict(zip(model_ids, raw_margins, strict=True))
                if not all(math.isfinite(v) for v in margins.values()):
                    raise ValueError('BGE returned a non-finite margin')
                model_status = 'ok'
                methods.extend((BGE, FLOOR))
    results = []
    totals = {method: [] for method in methods}
    for snapshot, (frozen, known, screened, truth) in prepared.items():
        rankings = {}
        for method in methods:
            ranked = rank(snapshot, frozen, method, margins)
            metrics = at_k(ranked, truth, frozen, k)
            totals[method].append(metrics)
            rankings[method] = {'ranked_event_ids': ranked, **metrics}
        results.append({
            'snapshot_at': snapshot.isoformat(), 'events_scored': len(truth),
            'important_events': sum(row.label == 2 for row in truth.values()),
            'challenging_events': sum(row.risk for row in truth.values()),
            'day_only_publication_times': sum(row.day_only for row in truth.values()),
            'known_examples_excluded': known,
            'screened_out': dict(sorted(screened.items())),
            'screened_out_important': sorted(eid for eid in screened if truth[eid].label == 2),
            'screened_out_challenging': sorted(eid for eid in screened if truth[eid].risk),
            'rule_eligible_ids': sorted(frozen),
            'semantic_margins': {eid: round(margins[eid], 7) for eid in sorted(frozen) if eid in margins},
            'methods': rankings,
        })
    return {
        'protocol': PROTOCOL, 'dataset_kind': 'editorial snapshot; not an RSS retrieval or returns test',
        'topic': topic, 'k': k, 'event_count': len(events), 'snapshot_count': len(groups),
        'label_scale': {'0': 'not useful', '1': 'background', '2': 'worth revisiting a thesis'},
        'risk_label': 'Explicit challenge to a stated thesis among label 2 events; not negative tone',
        'rules': 'Same headline prefilter and unique event IDs across all methods; known tuned examples omitted',
        'timing': 'China standard time; if an eligible day includes date-only items, all items that day tie in chronology',
        'limits': 'Not a test of RSS discovery, daily quotas, independent label agreement, or future market returns',
        'ablation': {'semantic_weight': SIGNAL_WEIGHT, 'margin_floor': MARGIN_FLOOR},
        'model': {'name': MODEL, 'revision': REVISION, 'device': 'cpu', 'status': model_status,
                  'error_type': model_error},
        'macro_by_snapshot': {method: macro(rows) for method, rows in totals.items()},
        'snapshots': results,
    }


def pkg_version(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=Path, default=DEFAULT_EVENTS)
    parser.add_argument('--topic', default=briefing.DEFAULT_TOPIC,
                        help='Topic for the shared prefilter (default: 中国 AI / AIoT).')
    parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--output', type=Path, help='Write JSON here instead of stdout.')
    model_mode = parser.add_mutually_exclusive_group()
    model_mode.add_argument('--rules-only', action='store_true', help='Offline run without loading BGE.')
    model_mode.add_argument('--require-bge', action='store_true', help='Fail if BGE cannot score the snapshot.')
    args = parser.parse_args()
    try:
        if args.output and args.output.resolve() == args.events.resolve():
            raise ValueError('JSON output must not overwrite the input CSV')
        data = args.events.read_bytes()
        results = eval_events(parse_events(data), args.topic, args.top_k,
                              model=None if args.rules_only else MarketRanker())
        model_status = results['model']['status']
        if args.require_bge and model_status != 'ok':
            raise ValueError(f'No BGE scores produced ({model_status}; {results["model"]["error_type"]}).')
        if model_status == 'unavailable':
            print(f'BGE unavailable ({results["model"]["error_type"]}); only reporting non-model results.',
                  file=sys.stderr)
        results.update({
            'data_sha256': hashlib.sha256(data).hexdigest(),
            'briefing_py_sha256': hashlib.sha256(Path(briefing.__file__).read_bytes()).hexdigest(),
            'market_model_py_sha256': hashlib.sha256(Path(market_model.__file__).read_bytes()).hexdigest(),
            'python_version': sys.version.split()[0],
            'packages': {name: pkg_version(name) for name in ('torch', 'transformers')},
        })
        payload = json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload, encoding='utf-8')
        else:
            print(payload, end='')
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()

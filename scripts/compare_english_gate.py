"""Compare the original and revised English gates on two finite, supplied pools.

No news retrieval, weight download or history. The output is a regression trace,
not a claim about what feeds returned on these dates. A publisher metadata probe
is NOT a historical RSS replay. Run with --check to verify the saved report.
"""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re

from scripts import briefing, chip_evidence, global_brief as live, replay_english_brief as frozen
from scripts.score_english_replay import GRADES, check, keyed

DATA = Path(__file__).resolve().parents[1] / 'data'
HOLDOUT_DAYS = ('2026-12-07', '2026-12-08', '2026-12-09')
POOLS = {
    'diagnostic': ('english_brief_audit', frozen.DAYS),
    'holdout': ('english_gate_holdout', HOLDOUT_DAYS),
}
SUMMARIES = {'none', 'rss', 'publisher', 'curated'}
NAMED = re.compile(r'\b(?:nvidia|nvda)\b', re.I)


def read_rows(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]


def closed_inputs(rows, days, *, has_metadata):
    """Validate evaluation inputs separately; labels and provenance never enter ranking."""
    fields = frozen.FIELDS | ({'summary', 'summary_type'} if has_metadata else set())
    pools = {day: {} for day in days}
    urls = set()
    for key, row in keyed(rows).items():
        check(set(row) == fields, f'{key}: missing fields or unexpected input columns')
        check(all(isinstance(row[k], str) and row[k].strip() for k in frozen.FIELDS),
              f'{key}: invalid headline metadata')
        if has_metadata:
            kind, text = row['summary_type'], row['summary']
            check(kind in SUMMARIES and isinstance(text, str)
                  and bool(text.strip()) == (kind != 'none'), f'{key}: bad summary provenance')
        stamp = datetime.fromisoformat(row['published_at'].replace('Z', '+00:00'))
        check(stamp.utcoffset() is not None, f'{key}: missing UTC offset')
        day = stamp.astimezone(frozen.ET).date().isoformat()
        check(day in pools, f'{key}: not in this date set')
        url = frozen.app._url(row['url'])
        check(url and url not in urls and live._url(row['url']) == url,
              f'{key}: invalid, repeated or ambiguous URL')
        pools[day][key] = (row, stamp)
        urls.add(url)
    check(all(pools.values()), 'Input pool missing a day')
    return pools


def grades_by_id(labels, pools):
    joined, assignments = keyed(labels), {}
    check(set(joined) == {i for pool in pools.values() for i in pool},
          'Unjudged inputs or extraneous labels')
    for day, pool in pools.items():
        for key, (source, _) in pool.items():
            label = joined[key]
            check(all(label[k] == v for k, v in source.items() if k in label)
                  and label.get('date_et', day) == day, f'{key}: metadata mismatch')
            event = label['event_id']
            check(isinstance(event, str) and event.strip(), 'Missing event ID')
            grades = tuple(label[field] for field in GRADES.values())
            check(all(type(g) is int and 0 <= g <= 2 for g in grades), f'{key}: invalid grade')
            check(assignments.setdefault(event, (day, grades)) == (day, grades),
                  f'{key}: inconsistent event dates/grades')
    return joined


def predict(pools, *, with_metadata):
    """Baseline and updated product see the same closed corpus, never the labels."""
    versions = {'baseline_title': (frozen.app, set()), 'revised_title': (live, set())}
    if with_metadata:
        kinds = {row['summary_type'] for pool in pools.values() for row, _ in pool.values()}
        if 'rss' in kinds:
            versions['revised_observed_rss'] = (live, {'rss'})
        if 'publisher' in kinds:
            versions['revised_publisher_probe'] = (live, {'publisher', 'rss'})
        # Curated snippets are never a substitute for captured publisher metadata.
        if 'curated' in kinds:
            versions['revised_curated_probe'] = (live, {'curated', 'publisher', 'rss'})
    predictions = {}
    for variant, (engine, sources) in versions.items():
        predictions[variant] = {}
        for topic in GRADES:
            daily = {}
            for day, pool in pools.items():
                summaries = {i: briefing.feed_summary(row['summary'], row['title'])
                             for i, (row, _) in pool.items()
                             if row.get('summary_type') in sources}
                run = frozen.replay_day(pool, day, topic, engine=engine, summaries=summaries)
                daily[day] = {s: run[s + '_ids'] for s in ('raw', 'screened', 'deduped', 'shown')}
            predictions[variant][topic] = daily
    return predictions


def assess_day(prediction, labels, topic, pool):
    """One hit per event; repeated cards consume a slot, never a second hit."""
    check(set(prediction['raw']) == set(pool), 'Missing candidates')
    prev = set(pool)
    grades = {labels[i]['event_id']: labels[i][GRADES[topic]] for i in pool}
    check(len(prediction['shown']) <= 5, 'Exceeded display budget')
    named = {labels[i]['event_id'] for i, (row, _) in pool.items() if NAMED.search(row['title'])}
    counts = {'underfilled_days': int(len(prediction['shown']) < 5)}
    for stage in ('raw', 'screened', 'deduped', 'shown'):
        ids = prediction[stage]
        check(len(set(ids)) == len(ids) and set(ids) <= prev, f'Invalid {stage} trace')
        prev = set(ids)
        events = {labels[i]['event_id'] for i in ids}
        counts[stage + '_titles'] = len(ids)
        for grade in (0, 1, 2):
            counts[f'{stage}_grade{grade}'] = sum(grades[e] == grade for e in events)
        counts[stage + '_unnamed_grade2'] = sum(grades[e] == 2 for e in events - named)
        if stage == 'shown':
            counts['repeated_slots'] = len(ids) - len(events)
            counts['grade0_slots'] = sum(labels[i][GRADES[topic]] == 0 for i in ids)
    return counts


def compare_pool(directory, days, *, with_metadata):
    inputs, labels = (directory / f'{name}.jsonl' for name in ('inputs', 'labels'))
    rows = read_rows(inputs)
    pools = closed_inputs(rows, days, has_metadata=with_metadata)
    predictions = predict(pools, with_metadata=with_metadata)
    # Deliberately read labels only after every watch/date/version has run.
    joined = grades_by_id(read_rows(labels), pools)
    report = {'inputs_sha256': frozen.digest(inputs), 'labels_sha256': frozen.digest(labels),
              'summary_sources': dict(Counter(row.get('summary_type', 'none') for row in rows)),
              'variants': {}}
    for tag, by_topic in predictions.items():
        reports = report['variants'][tag] = {}
        for topic, runs in by_topic.items():
            totals = Counter()
            for day, trace in runs.items():
                totals.update(assess_day(trace, joined, topic, pools[day]))
            reports[topic] = {'totals': dict(totals), 'days': runs}
    return report


def compare(data=DATA):
    frozen.check_sources()
    result = {'baseline': frozen.BASELINE,
              'revised_source_sha256': {p.name: frozen.digest(p) for p in
                                        (Path(live.__file__), Path(briefing.__file__), Path(chip_evidence.__file__))}}
    for name, (directory, days) in POOLS.items():
        result[name] = compare_pool(data / directory, days, with_metadata=(name == 'holdout'))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--output', type=Path)
    mode.add_argument('--check', type=Path)
    args = parser.parse_args()
    result = compare()
    if args.check:
        if result != json.loads(args.check.read_text(encoding='utf-8')):
            parser.error('Frozen data, product source hash, or outcomes changed.')
        print('Verified English gate: original diagnostics and independent labeled challenge.')
    elif args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
    else:
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

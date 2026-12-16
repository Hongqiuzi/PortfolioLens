"""Score a frozen, fully labeled English replay. No app imports or network calls.

The trial is a finite challenge set, not a sample of everything on a news feed.
A slot is a displayed lead item. Secondary citations do not earn extra hits.
"""
import argparse
import hashlib
import json
import math
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from statistics import mean

BASELINE = "5cd3483a93fdece96102c83f54b767d3f5afc9a2"
DAYS = ("2026-12-10", "2026-12-11", "2026-12-14")
ET = timezone(timedelta(hours=-5))  # EST for all three December windows.
GRADES = {"AI chips": "ai_chips_grade", "NVDA": "nvda_grade"}
STAGES = ("raw", "screened", "deduped")
ORDERINGS = {"chronological": "raw", "screened_chronological": "screened",
             "deduped_chronological": "deduped", "shown": "deduped"}
TOP = 5
NAMED = re.compile(r"\b(?:nvidia|nvda)\b", re.IGNORECASE)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def ratio(num, denom):
    return num / denom if denom else None


def dcg(grades):
    return sum((2 ** g - 1) / math.log2(i + 1) for i, g in enumerate(grades, 1))


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    check(dt.utcoffset() is not None, "Timestamps must have an explicit timezone")
    return dt.astimezone(ET)


def published(row, mode):
    value = row["published_at"]
    if row["time_precision"] != "day":
        return instant(value)
    clock = {"start": time.min, "end": time(23, 59, 59), "midpoint": time(12)}
    return datetime.combine(date.fromisoformat(value), clock[mode], ET)


def keyed(rows):
    out = {}
    for row in rows:
        key = row["id"]
        check(isinstance(key, str) and key and key not in out, "Missing or duplicate input id")
        out[key] = row
    return out


def closed_pool(gold, inputs):
    """Fail closed: an unjudged, missing, relabeled or mistimed row is not a negative."""
    rows, supplied = keyed(gold), keyed(inputs)
    check(rows.keys() == supplied.keys(), "Labels and supplied inputs do not match")
    events = {}
    for key, row in rows.items():
        check(set(supplied[key]) == {"id", "title", "publisher", "url", "published_at"}
              and all(row[k] == v for k, v in supplied[key].items()), f"Not blind input: {key}")
        check(row["time_precision"] in ("day", "minute", "second"), f"Unknown precision: {key}")
        day = published(row, "midpoint").date().isoformat()
        check(day in DAYS and row["date_et"] == day, f"Unexpected ET date: {key}")
        grades = tuple(row[g] for g in GRADES.values())
        check(all(type(g) is int and 0 <= g <= 2 for g in grades), f"Bad grades: {key}")
        eid = row["event_id"]
        link = row["nvda_link"]
        check(isinstance(eid, str) and eid and link in ("direct", "indirect", "none"),
              f"Invalid event id or relationship: {key}")
        label = day, grades, link
        check(events.setdefault(eid, label) == label, f"Inconsistent grades or dates for {eid}")
    return rows


def validate_run(run, rows, mode):
    """Check the complete pool, subset relations, cutoff, slots and baseline order."""
    midnight = datetime.combine(date.fromisoformat(run["day"]), time.min, ET)
    check(instant(run["as_of"]) == midnight + timedelta(days=1), "Invalid ET cutoff")
    ids = {k: run[k + "_ids"] for k in (*STAGES, *ORDERINGS)}
    for key, seq in ids.items():
        check(isinstance(seq, list) and len(seq) == len(set(seq)), f"Repeated row in {key}")
    check(set(ids["raw"]) == rows.keys(), "Incomplete raw pool or timestamp leakage")
    check(set(ids["deduped"]) <= set(ids["screened"]) <= set(ids["raw"]),
          "Inconsistent screen or deduplication")
    for name, parent in ORDERINGS.items():
        check(len(ids[name]) <= TOP and set(ids[name]) <= set(ids[parent]), f"Invalid {name}")
        if name != "shown":
            chronological = sorted(ids[parent], key=lambda i: (-published(rows[i], mode).timestamp(), i))
            check(ids[name] == chronological[:TOP], f"Bad time baseline: {name}")
    if "cards" in run:
        check([(c["slot"], c["id"]) for c in run["cards"]] ==
              list(enumerate(ids["shown"], 1)), "Card/slot mismatch")
    return ids


def coverage(counts, totals):
    for field in ("", "indirect_", "unnamed_"):
        counts[field + "recall"] = ratio(counts[field + "hits"], totals[field + "important"])
    return counts


def assess(run, rows, mode):
    ids = validate_run(run, rows, mode)
    field = GRADES[run["topic"]]
    events = {}
    for i in sorted(rows):
        row = rows[i]
        e = events.setdefault(row["event_id"], {
            "grade": row[field], "rows": [], "nvda_link": row["nvda_link"], "named": False})
        e["rows"].append(i)
        e["named"] |= bool(NAMED.search(row["title"]))
    important = {e for e, item in events.items() if item["grade"] == 2}
    indirect = {e for e in important if events[e]["nvda_link"] == "indirect"}
    unnamed = {e for e in important if not events[e]["named"]}
    ideal = dcg(sorted((e["grade"] for e in events.values()), reverse=True)[:TOP])
    totals = {"important": len(important), "indirect_important": len(indirect),
              "unnamed_important": len(unnamed), "ideal_dcg": ideal,
              "fixed_slots": TOP, "max_hits": min(TOP, len(important))}
    for card in run.get("cards", []):
        for i in card.get("also_reported_ids", []):
            check(i in ids["screened"], "Unknown secondary report")
            if rows[i]["event_id"] != rows[card["id"]]["event_id"]:
                events[rows[i]["event_id"]].setdefault("other_event_leads", []).append(card["id"])
    scores = {}
    for stage, seq in ids.items():
        seen, slots, grades = set(), [], []
        for rank, row_id in enumerate(seq, 1):
            eid = rows[row_id]["event_id"]
            repeated = eid in seen
            seen.add(eid)
            if stage in ORDERINGS:
                g = events[eid]["grade"]
                slots.append({"rank": rank, "id": row_id, "event_id": eid,
                              "grade": g, "repeat": repeated})
                grades.append(0 if repeated else g)
        scores[stage] = record = coverage({
            "rows": len(seq), "events": len(seen), "hits": len(important & seen),
            "indirect_hits": len(indirect & seen), "unnamed_hits": len(unnamed & seen)}, totals)
        if stage in ORDERINGS:
            record.update(slots=slots, repeated_slots=len(seq) - len(seen),
                          grade_zero_slots=sum(s["grade"] == 0 for s in slots),
                          precision_at_5=record["hits"] / TOP, dcg=dcg(grades),
                          ndcg_at_5=ratio(dcg(grades), ideal))
        if stage in ("screened", "deduped", "shown"):
            for eid in sorted(important - seen):
                events[eid].setdefault("first_absent_at", stage)
    return {"reference": totals, "events": events, "stages": scores}


def aggregate(daily):
    """Each day's normalized score gets one vote. Pooled ratios use total counts."""
    totals = {key: sum(day["reference"][key] for day in daily)
              for key in daily[0]["reference"]}
    macro, micro = {}, {}
    for stage in (*STAGES, *ORDERINGS):
        values = [day["stages"][stage] for day in daily]
        counters = ["rows", "events", "hits", "indirect_hits", "unnamed_hits"]
        rates = ["recall", "indirect_recall", "unnamed_recall"]
        if stage in ORDERINGS:
            counters.extend(["repeated_slots", "grade_zero_slots", "dcg"])
            rates.extend(["precision_at_5", "ndcg_at_5"])
        pooled = coverage({key: sum(v[key] for v in values) for key in counters}, totals)
        if stage in ORDERINGS:
            pooled.update(precision_at_5=pooled["hits"] / totals["fixed_slots"],
                          pooled_dcg_over_ideal=ratio(pooled["dcg"], totals["ideal_dcg"]))
        micro[stage] = pooled
        macro[stage] = {}
        for key in rates:
            valid = [v[key] for v in values if v[key] is not None]
            macro[stage][key] = mean(valid) if valid else None
    totals["days"] = len(daily)
    for key in ("important", "indirect_important", "unnamed_important", "ideal_dcg"):
        totals["days_with_" + key] = sum(day["reference"][key] > 0 for day in daily)
    return {"reference": totals, "micro": micro, "macro": macro}


def score(gold, inputs, replay):
    rows = closed_pool(gold, inputs)
    check(replay["baseline"] == BASELINE, "Unexpected app release")
    runs = {(r["topic"], r["day"]): r for r in replay["runs"]}
    expected = {(t, d) for t in GRADES for d in DAYS}
    check(runs.keys() == expected and len(runs) == len(replay["runs"]), "Missing or repeated run")
    has_dates = any(r["time_precision"] == "day" for r in rows.values())
    report = {"baseline": BASELINE, "has_date_only": has_dates, "topics": {}}
    for topic in GRADES:
        by_day, sensitivity = {}, {}
        for d in DAYS:
            run = runs[topic, d]
            pool = {i: r for i, r in rows.items() if r["date_et"] == d}
            by_day[d] = assess(run, pool, "midpoint")
            if has_dates:
                for mode in ("start", "end", "timed_only"):
                    variant = run["time_sensitivity"][mode] if "time_sensitivity" in run else run
                    check("time_sensitivity" in run or all(r["time_precision"] != "day"
                                                           for r in pool.values()),
                          "Date-only rows require alternate clock runs")
                    check((variant["topic"], variant["day"]) == (topic, d), "Wrong sensitivity run")
                    selected = {i: r for i, r in pool.items() if mode != "timed_only"
                                or r["time_precision"] != "day"}
                    sensitivity.setdefault(mode, []).append(assess(variant, selected, mode))
        report["topics"][topic] = {"by_day": by_day, "summary": aggregate(list(by_day.values())),
                                   "sensitivity": {k: aggregate(v) for k, v in sensitivity.items()}}
    return report


def run_files(gold, inputs, rankings):
    files = {key: path.read_bytes().replace(b"\r\n", b"\n")
             for key, path in (("gold", gold), ("inputs", inputs), ("rankings", rankings))}
    hashes = {key: hashlib.sha256(data).hexdigest() for key, data in files.items()}
    replay = json.loads(files["rankings"])
    check(hashes["inputs"] == replay["input_sha256"], "Replay input SHA-256 mismatch")
    labels = [json.loads(line) for line in files["gold"].splitlines()]
    supplied = [json.loads(line) for line in files["inputs"].splitlines()]
    report = score(labels, supplied, replay)
    report["sha256"] = hashes  # LF-normalized, including on Windows
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("gold", "inputs", "rankings"):
        parser.add_argument("--" + arg, type=Path, required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--output", type=Path)
    target.add_argument("--check", type=Path)
    args = parser.parse_args()
    result = run_files(args.gold, args.inputs, args.rankings)
    if args.check:
        if json.loads(args.check.read_bytes()) != result:
            parser.error("Score differs from archived results")
        print(f"Verified scores for {len(GRADES) * len(DAYS)} watch-days.")
    else:
        check(args.output.resolve() not in {p.resolve() for p in (args.gold, args.inputs, args.rankings)},
              "Output must be separate from the frozen inputs")
        data = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        args.output.write_bytes(data.encode("utf-8"))


if __name__ == "__main__":
    main()

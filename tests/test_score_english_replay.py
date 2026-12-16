"""Synthetic tests for the offline scorer; no feeds, models, or stored labels."""
from copy import deepcopy
from datetime import date, timedelta
from math import log2
import unittest

from scripts import score_english_replay as metrics


def fixture():
    first, second, third = metrics.DAYS
    # a+b are two reports on the same event. d is important but merged with e.
    def row(i, day, event, chips, nvda, link="none"):
        hour = 9 + ord(i) - ord("a")
        return dict(id=i, date_et=day, title="NVDA" if i in "ae" else "A test headline",
                    publisher="example", url=f"https://example.org/{i}", time_precision="minute",
                    published_at=f"{day}T{hour:02}:30-05:00", event_id=event,
                    ai_chips_grade=chips, nvda_grade=nvda, nvda_link=link)
    gold = [row("a", first, "A", 2, 2, "direct"), row("b", first, "A", 2, 2, "direct"),
            row("c", first, "C", 1, 0), row("d", first, "D", 2, 2, "indirect"),
            row("e", first, "E", 0, 0), row("f", first, "F", 0, 0),
            row("g", second, "G", 2, 0), row("h", third, "H", 0, 0)]
    inputs = [{k: r[k] for k in ("id", "title", "publisher", "url", "published_at")} for r in gold]
    runs = []
    for topic in metrics.GRADES:
        for day, raw, gate, leads, shown in [(first, "abcdef", "abcde", "abce", "abce"),
                                             (second, "g", "g", "g", "g"), (third, "h", "", "", "")]:
            tomorrow = date.fromisoformat(day) + timedelta(days=1)
            runs.append(dict(topic=topic, day=day, as_of=f"{tomorrow}T00:00:00-05:00",
                             raw_ids=list(raw), screened_ids=list(gate), deduped_ids=list(leads),
                             shown_ids=list(shown), chronological_ids=list(raw[::-1][:5]),
                             screened_chronological_ids=list(gate[::-1][:5]),
                             deduped_chronological_ids=list(leads[::-1][:5]),
                             cards=[dict(id=i, slot=n, also_reported_ids=["d"] if i == "e" else [])
                                    for n, i in enumerate(shown, 1)]))
    return gold, inputs, dict(baseline=metrics.BASELINE, runs=runs)


class TestEnglishReplayScore(unittest.TestCase):
    def test_duplicate_uses_slot_and_whole_pool_sets_ideal(self):
        topics = metrics.score(*fixture())["topics"]
        first, _, last = metrics.DAYS
        result = topics["AI chips"]["by_day"][first]
        self.assertEqual(result["reference"]["important"], 2)
        self.assertEqual(result["stages"]["screened"]["hits"], 2)
        self.assertEqual(result["events"]["D"]["first_absent_at"], "deduped")
        self.assertEqual(result["events"]["D"]["other_event_leads"], ["e"])
        shown = result["stages"]["shown"]
        self.assertEqual((shown["hits"], shown["repeated_slots"], shown["grade_zero_slots"]), (1, 1, 1))
        self.assertEqual((shown["unnamed_recall"], shown["indirect_recall"]), (0, 0))
        self.assertEqual((shown["precision_at_5"], shown["recall"]), (.2, .5))
        self.assertAlmostEqual(shown["ndcg_at_5"], 3.5 / (3 + 3 / log2(3) + .5))
        empty = topics["AI chips"]["by_day"][last]["stages"]["shown"]
        self.assertEqual((empty["precision_at_5"], empty["recall"], empty["ndcg_at_5"]), (0, None, None))
        summary = topics["AI chips"]["summary"]
        self.assertAlmostEqual(summary["micro"]["shown"]["recall"], 2 / 3)
        self.assertAlmostEqual(summary["micro"]["shown"]["precision_at_5"], 2 / 15)
        self.assertAlmostEqual(summary["macro"]["shown"]["recall"], .75)
        self.assertEqual(topics["NVDA"]["summary"]["reference"]["important"], 2)

    def test_fail_closed(self):
        for mutate in (lambda g, i, r: g.pop(), lambda g, i, r: i[0].update(nvda_grade=2),
                       lambda g, i, r: g[0].update(ai_chips_grade=0),
                       lambda g, i, r: g[0].update(date_et=metrics.DAYS[2]),
                       lambda g, i, r: r["runs"].pop(),
                       lambda g, i, r: r["runs"][0]["raw_ids"].pop(),
                       lambda g, i, r: r["runs"][0]["shown_ids"].append("absent"),
                       lambda g, i, r: r["runs"][0]["chronological_ids"].reverse()):
            data = fixture()
            mutate(*data)
            with self.assertRaises(ValueError):
                metrics.score(*data)

    def test_exact_only_sensitivity_drops_date_only_event_not_other_days(self):
        gold, inputs, replay = fixture()
        for record in (gold[-2], inputs[-2]):
            record["published_at"] = metrics.DAYS[1]
        gold[-2]["time_precision"] = "day"
        for run in replay["runs"]:
            if run["day"] == metrics.DAYS[1]:
                timed = {k: [] if isinstance(v, list) else v for k, v in run.items()}
                run["time_sensitivity"] = {"start": deepcopy(run), "end": deepcopy(run),
                                           "timed_only": timed}
        result = metrics.score(gold, inputs, replay)["topics"]["AI chips"]
        self.assertEqual(result["summary"], result["sensitivity"]["start"])
        self.assertEqual(result["sensitivity"]["timed_only"]["reference"]["important"], 2)

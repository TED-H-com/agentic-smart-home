"""Native presets have no arbitrary action or target expansion."""
import runpy
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "candidates/haos_discovery/custom_components/agentic_discovery/recipes.py"
namespace = runpy.run_path(str(MODULE))
recipe, compile_rule, decode_rule = (namespace[k] for k in ("recipe", "compile_rule", "decode_rule"))


class Recipes(unittest.TestCase):
    def test_time_and_restore(self):
        old = recipe("light.desk", "sunset")
        revised = recipe("light.desk", "18:05")
        cfg = compile_rule(revised, old)
        self.assertEqual(cfg["triggers"], [{"trigger": "time", "at": "18:05:00"}])
        self.assertEqual(decode_rule({"id": "x", **cfg}), (revised, old))
        self.assertEqual(cfg["actions"], [{"action": "light.turn_on", "target": {"entity_id": "light.desk"}}])
        self.assertEqual(cfg["conditions"][0]["for"], "00:01:00")
        for key in ("alias", "conditions", "actions", "description", "mode"):
            self.assertIsNone(decode_rule({**cfg, key: "changed"}))

    def test_timeslot_requires_distinct_days_and_unique_winner(self):
        from datetime import UTC, datetime

        def sample(day, hour=18):
            stamp = datetime(2026, 1, day, hour, 22, tzinfo=UTC)
            return [(stamp, "off"), (stamp, "on")]

        pattern = namespace["pattern"]
        self.assertEqual(pattern(sample(1) * 5)["when"], "")
        regular = sample(1) + sample(2) + sample(3)
        self.assertEqual(pattern(regular), {"when": "18:15", "matches": 3, "days": 3})
        self.assertEqual(pattern(regular + sample(4, 20) + sample(5, 20) + sample(6, 20))["when"], "")
        self.assertEqual(pattern([(sample(1)[0][0], "on")])["days"], 0)

    def test_gap_and_overlap_are_not_guessed(self):
        from datetime import UTC, date, datetime
        from zoneinfo import ZoneInfo

        zone = ZoneInfo("America/New_York")
        tick = namespace["utc_instant"]
        self.assertIsNone(tick(date(2026, 3, 8), "02:30", zone))
        self.assertIsNone(tick(date(2026, 11, 1), "01:30", zone))
        self.assertEqual(tick(date(2026, 3, 8), "03:30", zone), datetime(2026, 3, 8, 7, 30, tzinfo=UTC))

    def test_week_matches_ha_days_and_old_descriptions_round_trip(self):
        from datetime import date

        old = recipe("light.desk", "18:30", device="desk")
        self.assertNotIn("week", old)
        new = recipe(**old, week="1357")
        updated = compile_rule(new, old)
        self.assertEqual(updated["conditions"][-1],
                         {"condition": "time", "weekday": ["mon", "wed", "fri", "sun"]})
        self.assertEqual(decode_rule(updated), (new, old))
        self.assertEqual(decode_rule(compile_rule(old, new)), (old, new))
        for day in range(1, 8):
            self.assertEqual(namespace["applies"](date(2026, 6, day), week="1357"), day % 2 == 1)
        for invalid in ("11", "8", "0", "1234567", "51", "15 ", None, [1]):
            with self.assertRaises(ValueError):
                recipe("light.a", "sunset", week=invalid)
        with self.assertRaises(ValueError):
            recipe("light.a", "05:00", on_date="2027-01-01", week="12")

    def test_chat_drafts_have_no_implicit_write_or_assumed_time(self):
        from datetime import date

        today = date(2026, 12, 31)
        parse = namespace["schedule"]
        self.assertEqual(parse("平日 18：30 開玄關燈", today),
                         {"query": "玄關燈", "week": "12345", "when": "18:30", "on_date": ""})
        self.assertEqual(parse("Turn on Hall Light at sunset on weekends", today),
                         {"query": "hall light", "week": "67", "when": "sunset", "on_date": ""})
        self.assertEqual(parse("明天 7:05 打開 light.entry", today)["on_date"], "2027-01-01")
        for phrase in ("turn on entry", "turn on lamp at 08:30", "不要每天 19:00 開燈", "明晚 6:30 開燈",
                       "turn on entry at 24:00 daily", "今天日落開玄關燈", "明天 20:70 開燈"):
            self.assertIsNone(parse(phrase, today))

    def test_forecasts_filter_in_local_time_and_bound_replay(self):
        from datetime import UTC, datetime, timedelta
        from zoneinfo import ZoneInfo

        start = datetime(2026, 12, 31, 15, tzinfo=UTC)
        zone = ZoneInfo("America/Los_Angeles")
        end = start + timedelta(days=14)
        events = namespace["occurrences"]

        def sunset(day):
            return datetime(day.year, day.month, day.day, 1, tzinfo=UTC)

        found, _ = events(start, end, zone, "sunset", "", "5", sunset)
        self.assertEqual([t.astimezone(zone).day for t in found], [1, 8])
        found, _ = events(start, end, zone, "18:00", "", "12345", sunset)
        self.assertEqual([t.astimezone(zone).day for t in found], [31, 1, 4])
        found, _ = events(start, end, zone, "18:00", "2027-01-05", "", sunset)
        self.assertEqual(len(found), 1)
        self.assertEqual(events(start, found[0], zone, "18:00", "2027-01-05", "", sunset), ([], False))

    def test_scope(self):
        for bad in ("all", "switch.tv", "light.a,light.b", "light.{{states}}"):
            with self.assertRaises(ValueError):
                recipe(bad, "sunset")
        for bad in ("24:00", "0:30", "binary_sensor.x\n", "all", "light.desk"):
            with self.assertRaises(ValueError):
                recipe("light.desk", bad)
        with self.assertRaises(ValueError):
            compile_rule(recipe("light.desk", "sunset"), recipe("light.other", "sunset"))

    def test_single_day_and_motion(self):
        plan = recipe("light.desk", "09:00", "2027-01-01")
        self.assertIn("2027-01-01", compile_rule(plan)["conditions"][1]["value_template"])
        for day in ("2027-02-30", "20270101", "{{bad}}"):
            with self.assertRaises(ValueError):
                recipe("light.desk", "09:00", day)
        motion = recipe("light.desk", "binary_sensor.hall")
        self.assertEqual(compile_rule(motion)["triggers"][0]["from"], "off")

    def test_replay_is_conservative_about_missing_history_and_recent_changes(self):
        rows = [(100, "off"), (200, "on"), (210, "unavailable"), (225, "off")]
        self.assertEqual(namespace["replay"](rows, [10, 159, 160, 200, 220, 225, 285]),
                         {"eligible": 2, "skipped": 3, "unknown": 2})


class Overlap(unittest.TestCase):
    def test_weekday_intersection(self):
        plans = {days: recipe("light.porch", "sunset", week=days) for days in ("12345", "145", "67", "4")}
        plans["other"] = recipe("light.porch", "19:20")
        plans["hall"] = recipe("light.hall", "sunset")
        self.assertEqual(namespace["overlaps"](plans), {"12345", "145", "4"})
        plans["every"] = recipe("light.porch", "sunset")
        self.assertEqual(namespace["overlaps"](plans), {"12345", "145", "4", "67", "every"})

    def test_dates_match_only_exact_day_or_weekly(self):
        dates = {day: recipe("light.porch", "18:00", day)
                 for day in ("2027-01-04", "2027-01-11", "2027-01-12")}
        self.assertFalse(namespace["overlaps"](dates))
        dates["copy"] = dates["2027-01-04"]
        self.assertEqual(namespace["overlaps"](dates), {"copy", "2027-01-04"})
        dates["mon"] = recipe("light.porch", "18:00", week="1")
        self.assertEqual(namespace["overlaps"](dates), {"copy", "2027-01-04", "2027-01-11", "mon"})

    def test_motion_must_share_sensor_and_day(self):
        plans = {day: recipe("light.porch", "binary_sensor.pir", week=day) for day in ("1", "12", "3")}
        plans["other"] = recipe("light.porch", "binary_sensor.second")
        self.assertEqual(namespace["overlaps"](plans), {"1", "12"})


class SpokenTime(unittest.TestCase):
    def test_explicit_clocks(self):
        from datetime import date

        for text, expected in {
            "平日晚上 18:30 開玄關燈": "18:30",
            "平日晚上六點半開玄關燈": "18:30",
            "週末下午兩點05分開玄關燈": "14:05",
            "今天中午十二點開玄關燈": "12:00",
            "明天凌晨十二點半開玄關燈": "00:30",
            "每天早上七點開玄關燈": "07:00",
            "Turn on hall at 6:30 PM on weekdays": "18:30",
            "Turn on hall at 12 a.m. tomorrow": "00:00",
            "Turn on hall at 12:05pm daily": "12:05",
        }.items():
            self.assertEqual(namespace["schedule"](text, date(2026, 12, 31))["when"], expected, text)

    def test_inconsistent_or_ambiguous_clocks(self):
        from datetime import date

        for text in ("平日晚上十二點開燈", "每天下午七點開燈", "平日早上 18:30 開燈", "每天早上十十點開燈",
                     "每天11點80分開燈", "每天晚上3:30開燈", "明天不開燈", "晚上七點開燈",
                     "turn on lamp at 0pm daily", "turn on lamp at 13:00 PM daily", "turn on lamp at 7 daily"):
            self.assertIsNone(namespace["schedule"](text, date(2026, 12, 31)), text)

    def test_recurring_weekday_lists(self):
        from datetime import date

        for text, days in {
            "每週一、三、五晚上六點半開玄關燈": "135",
            "每周五和周一 19:05 開 light.entry": "15",
            "每週六日早上八點開玄關燈": "67",
            "每週一二三四五六日 17:00 開玄關燈": "",
            "turn on entry at 6:30pm every Wednesday and Monday": "13",
            "turn on entry at 18:00 on Mondays, Thursdays, and Saturdays": "146",
            "Turn on study at sunset on Sundays": "7",
        }.items():
            result = namespace["schedule"](text, date(2027, 1, 1))
            self.assertEqual(result["week"], days, text)
            self.assertEqual(result["on_date"], "")
        self.assertEqual(namespace["schedule"]("明晚六點半開玄關燈", date(2026, 12, 31)),
                         {"query": "玄關燈", "when": "18:30", "on_date": "2027-01-01", "week": ""})

    def test_incomplete_weekdays_do_not_become_daily(self):
        from datetime import date

        for text in ("週一六點開燈", "每週一、一日落開燈", "每週一、日落開燈", "明晚早上六點開燈",
                     "turn on lamp at 7pm on Monday", "turn on lamp at sunset every Friday and Friday",
                     "turn on lamp at 6pm on Tuesdays except holidays"):
            self.assertIsNone(namespace["schedule"](text, date(2026, 12, 31)), text)


class SharedDates(unittest.TestCase):
    def test_remaining_days_never_widen_a_request(self):
        plan = recipe("light.porch", "sunset", week="12345")
        other = {"first": recipe("light.porch", "sunset", week="126"),
                 "second": recipe("light.porch", "sunset", week="357"),
                 "changed": recipe("light.porch", "sunset", device="elsewhere")}
        check = namespace["conflict_dates"]
        self.assertEqual(check(plan, other), ({"first": "12", "second": "35"}, "4"))
        other["all"] = recipe("light.porch", "sunset")
        self.assertEqual(check(plan, other)[1], "")
        self.assertEqual(check(plan, {}), ({}, ""))

    def test_one_off_does_not_remove_every_monday(self):
        check = namespace["conflict_dates"]
        once = recipe("light.porch", "08:30", on_date="2027-01-04")
        repeat = recipe("light.porch", "08:30", week="123")
        self.assertEqual(check(once, {"rule": repeat}), ({"rule": "2027-01-04"}, ""))
        self.assertEqual(check(repeat, {"rule": once}), ({"rule": "2027-01-04"}, ""))
        self.assertEqual(check(once, {"rule": {**once, "on_date": "2027-01-11"}}), ({}, ""))

    def test_overlap_index_and_preview_agree_for_every_weekly_pair(self):
        from itertools import combinations

        variants = [recipe("light.a", "18:00", week="" if mask == 127 else
                           "".join(str(n + 1) for n in range(7) if mask & (1 << n))) for mask in range(1, 128)]
        for first, second in combinations(variants, 2):
            shared, free = namespace["conflict_dates"](first, {"b": second})
            self.assertEqual(bool(shared), bool(namespace["overlaps"]({"a": first, "b": second})))
            if shared:
                self.assertFalse(set(free) & set(shared["b"]))
                self.assertEqual(set(free + shared["b"]), set(first.get("week", "1234567")))


class ReplayDetail(unittest.TestCase):
    def test_report_does_not_leak_raw_values(self):
        from datetime import UTC

        rows = [(100, "off"), (180, "on"), (190, "private"), (250, "off")]
        report = namespace["replay_report"](rows, iter([5, 159.9, 160, 180, 215, 310]), UTC)
        self.assertEqual([event["reason"] for event in report["events"]],
                         ["eligible", "unknown", "already_on", "eligible", "recent_off", "unknown"])
        self.assertEqual([report[key] for key in ("eligible", "skipped", "unknown")], [2, 2, 2])
        self.assertNotIn("private", str(report))
        self.assertEqual(namespace["replay_report"](rows, [], UTC)["status"], "no_events")

    def test_rollup_keeps_counts_beyond_visible_rows(self):
        from datetime import UTC

        report = namespace["replay_report"]([(0, "off")], range(1000), UTC)
        self.assertEqual(len(report["events"]), 12)
        self.assertEqual(report["eligible"], 940)
        self.assertEqual(report["skipped"], 60)
        self.assertEqual(report["events"][0]["time"], "1970-01-01T00:16:39+00:00")

    def test_fold_keeps_offsets(self):
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo

        times = [datetime(2026, 11, 1, n, 30, tzinfo=UTC).timestamp() for n in (5, 6)]
        report = namespace["replay_report"]([(0, "off")], times, ZoneInfo("America/New_York"))
        self.assertEqual([item["time"] for item in report["events"]],
                         ["2026-11-01T01:30:00-05:00", "2026-11-01T01:30:00-04:00"])

    def test_single_pass_and_equal_time_updates(self):
        from datetime import UTC

        rows = iter([(10, "off"), (70, "on"), (70, "off"), (130, "unknown"), (140, "off")])
        report = namespace["replay_report"](rows, iter([10, 70, 129, 130, 200]), UTC)
        self.assertEqual([row["reason"] for row in report["events"]],
                         ["eligible", "unknown", "recent_off", "recent_off", "recent_off"])
        self.assertEqual(report["skipped"], 3)

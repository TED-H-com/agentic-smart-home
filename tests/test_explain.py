import runpy
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "candidates/haos_discovery/custom_components/agentic_discovery/explain.py"
outcome = runpy.run_path(str(MODULE))["outcome"]


class Explanation(unittest.TestCase):
    def test_separate_runs_do_not_clear_each_other(self):
        cases = [
            ({"script_execution": "failed_conditions"}, "condition"),
            ({"script_execution": "finished"}, "finished"),
            ({"script_execution": "finished", "error": "private"}, "error"),
            ({"not_triggered": True}, "not_triggered"),
            ({"script_execution": "aborted"}, "stopped"),
            ({"state": "running"}, "running"),
            ({}, "unknown"),
        ]
        self.assertEqual([outcome(record) for record, _ in cases], [label for _, label in cases])

    def test_last_night_filters_before_limit_and_preserves_both_clock_folds(self):
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo

        helpers = runpy.run_path(str(MODULE))
        zone = ZoneInfo("America/New_York")
        now = datetime(2026, 11, 1, 16, tzinfo=zone)
        window = helpers["time_range"]("last_night", now)
        times = [
            "2026-10-31T17:59:59-04:00", "2026-10-31T18:00:00-04:00",
            datetime(2026, 11, 1, 5, 35, tzinfo=UTC), "2026-11-01T01:12:00-05:00",
            "2026-11-01T06:00:00-05:00", "bad", None, "2026-11-01T04:01:02",
        ] + ["2026-11-01T10:00:00-05:00"] * 8
        rows = [{"timestamp": {"start": value}} for value in times]
        rows.append({})
        chosen = helpers["recent_runs"](rows, now, window)
        self.assertEqual([s.strftime("%H:%M %z") for s, _ in chosen],
                         ["01:12 -0500", "01:35 -0400", "18:00 -0400"])
        self.assertEqual(len(helpers["recent_runs"](rows, now, None)), 5)
        self.assertEqual(len(helpers["recent_runs"](rows, now, helpers["time_range"]("yesterday", now))), 2)
        with self.assertRaises(ValueError):
            helpers["time_range"]("invalid", now)

    def test_guard_messages_are_bounded(self):
        guard = runpy.run_path(str(MODULE))["blocked_step"]
        plan = {"device": "internal", "week": "12345"}
        self.assertIn("60", guard("condition/0/entity_id/0", plan, True))
        self.assertIn("identity", guard("condition/1", plan, False))
        self.assertIn("weekday", guard("condition/2", plan, False))
        self.assertEqual(guard("action/0", plan, True), "")
        self.assertEqual(guard("condition/9", plan, False), "")

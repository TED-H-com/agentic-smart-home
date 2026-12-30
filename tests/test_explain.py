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

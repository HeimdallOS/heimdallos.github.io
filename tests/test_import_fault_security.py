# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Display titles must not change workflow identity or public report IDs."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "fault_security", Path(__file__).resolve().parents[1] / "scripts/import-fault-security.py")
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)


class WorkflowIdentityTests(unittest.TestCase):
    def test_candidate_title_uses_stable_security_identity(self):
        run = {"name": "redteam v1.15.0-heimdall.1", "status": "completed",
               "path": ".github/workflows/heimdall-redteam.yaml"}
        self.assertEqual(importer.workflow_key(run), "redteam")

    def test_a_display_name_does_not_authorize_another_workflow(self):
        with self.assertRaises(SystemExit):
            importer.workflow_key({"name": "redteam", "status": "completed",
                                   "path": ".github/workflows/release.yaml"})

    def test_incomplete_runs_are_not_imported(self):
        with self.assertRaises(SystemExit):
            importer.workflow_key({"status": "in_progress",
                                   "path": ".github/workflows/heimdall-redteam.yaml"})


class AttemptEvidenceTests(unittest.TestCase):
    def test_previous_attempt_cannot_supply_current_verdict(self):
        old = {"name": "scenario-report", "expired": False, "id": 1,
               "created_at": "2026-12-13T05:33:08Z"}
        self.assertIsNone(importer.current_report([old], "scenario-report", "2026-12-13T05:40:00Z"))

    def test_newest_current_report_is_selected(self):
        old = {"name": "scenario-report", "expired": False, "id": 1,
               "created_at": "2026-12-13T05:33:08Z"}
        fresh = dict(old, id=2, created_at="2026-12-13T06:30:00Z")
        expired = dict(fresh, id=3, expired=True)
        unrelated = dict(fresh, id=4, name="private-results")
        self.assertEqual(importer.current_report([old, fresh, expired, unrelated],
                         "scenario-report", "2026-12-13T05:40:00Z"), fresh)


if __name__ == "__main__":
    unittest.main()

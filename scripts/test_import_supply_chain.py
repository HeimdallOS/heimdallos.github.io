# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("import_supply_chain", Path(__file__).with_name("import-supply-chain.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ReportEvidence(unittest.TestCase):
    def test_skipped_registration_and_pr_runs_are_not_release_evidence(self):
        run = {"status": "completed", "conclusion": "success", "event": "workflow_dispatch", "path": ".github/workflows/heimdall-reproducible.yaml"}
        self.assertTrue(module.eligible(run))
        self.assertFalse(module.eligible(run, [{"conclusion": "skipped"}]))
        self.assertFalse(module.eligible(dict(run, conclusion="skipped")))
        self.assertFalse(module.eligible(dict(run, event="pull_request")))
        self.assertFalse(module.eligible(dict(run, path="other.yaml")))

    def test_old_attempt_expired_and_oversized_artifacts_are_rejected(self):
        run = {"run_started_at": "2026-12-13T08:00:00Z"}
        artifact = {"expired": False, "created_at": "2026-12-13T08:01:00Z", "size_in_bytes": 100}
        self.assertTrue(module.current_artifact(artifact, run))
        self.assertFalse(module.current_artifact(dict(artifact, created_at="2026-12-13T07:59:00Z"), run))
        self.assertFalse(module.current_artifact(dict(artifact, expired=True), run))
        self.assertFalse(module.current_artifact(dict(artifact, size_in_bytes=100*1024*1024), run))

    def test_only_remaining_fixable_threshold_findings_count(self):
        def match(severity, state):
            return {"vulnerability": {"severity": severity, "fix": {"state": state}}}
        self.assertEqual(module.findings("image.grype.json", {"matches": [match("High", "fixed"), match("Critical", "not-fixed"), match("Unknown", "fixed")], "ignoredMatches": [match("Critical", "fixed")]}), 1)
        self.assertEqual(module.findings("image.trivy.json", {"Results": [{"Vulnerabilities": [{"Severity": "HIGH", "FixedVersion": "2"}, {"Severity": "CRITICAL"}]}]}), 1)

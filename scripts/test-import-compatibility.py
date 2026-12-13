#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
import importlib.util
import io
import json
from pathlib import Path
import unittest
import zipfile
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("compat", Path(__file__).with_name("import-compatibility.py"))
compat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compat)


def parse(text, conclusion="failure", suite="clients"):
    recording = (json.dumps({"version": 2}) + "\n" + json.dumps([0, "o", text]) + "\n").encode()
    return {row["name"]: row for row in compat.scenarios(recording, suite, conclusion, "run", "cast")}


class Results(unittest.TestCase):
    def test_partial_failure_preserves_completed_commands(self):
        rows = parse("COMPAT_PASS upstream-same-heimdall gen-config\r\nCOMPAT_START upstream-same-heimdall apply-config\r\n")
        self.assertEqual(rows["upstream-same-heimdall: gen-config"]["verdict"], "pass")
        self.assertEqual(rows["upstream-same-heimdall: apply-config"]["verdict"], "fail")
        self.assertEqual(rows["upstream-same-heimdall: bootstrap"]["verdict"], "not-run")

    def test_cancelled_command_is_not_a_test_failure(self):
        rows = parse("COMPAT_START upstream-same-heimdall health\n", "cancelled")
        self.assertEqual(rows["upstream-same-heimdall: health"]["verdict"], "not-run")

    def test_unsupported_reset_never_becomes_a_pass(self):
        rows = parse("COMPAT_UNSUPPORTED upstream-same-heimdall reset-dry-run\n", "success")
        self.assertEqual(rows["upstream-same-heimdall: reset-dry-run"]["verdict"], "not-run")
        self.assertIn("no reset was sent", rows["upstream-same-heimdall: reset-dry-run"]["notes"])

    def test_corpus_requires_acceptance_not_just_validation(self):
        rows = parse("COMPAT_START corpus bond\nCOMPAT_ACCEPTED bond\nCOMPAT_START corpus vlan\n", suite="corpus")
        self.assertEqual(rows["corpus: bond"]["verdict"], "pass")
        self.assertEqual(rows["corpus: vlan"]["verdict"], "fail")
        self.assertEqual(len(rows), 10)

    def test_unknown_output_cannot_add_scenarios(self):
        rows = parse("prefix COMPAT_PASS arbitrary bogus\nCOMPAT_PASS arbitrary bogus\n")
        self.assertEqual(len(rows), 39)
        self.assertTrue(all(row["verdict"] == "not-run" for row in rows.values()))

    def test_full_suite_includes_ecosystem_fallback(self):
        rows = parse("COMPAT_PASS ecosystem capi-apply\n", suite="full")
        self.assertEqual(len(rows), 57)
        self.assertIn("not infrastructure lifecycle", rows["ecosystem: capi-apply"]["notes"])

    def test_previous_minor_refusal_is_explicit(self):
        rows = parse("COMPAT_UNSUPPORTED upstream-previous-heimdall upgrade-k8s\n", "success")
        row = rows["upstream-previous-heimdall: upgrade-k8s"]
        self.assertEqual(row["verdict"], "not-run")
        self.assertIn("#123", row["notes"])

    def test_missing_artifact_does_not_invent_tested_version(self):
        with patch.object(compat.import_run, "get", return_value={"artifacts": []}):
            self.assertEqual(compat.artifact_payload(123), (None, None))


    def test_rerun_cannot_reuse_previous_attempt_artifact(self):
        artifact = {"id": 1, "name": "compatibility-recording", "expired": False,
                    "created_at": "2026-12-13T05:58:44Z"}
        with patch.object(compat.import_run, "get", return_value={"artifacts": [artifact]}) as get:
            self.assertEqual(compat.artifact_payload(123, "2026-12-13T06:03:58Z"), (None, None))
            get.assert_called_once()

    def test_newest_current_attempt_artifact_wins(self):
        metadata = {"schema": 1, "version": "v1.15.0-heimdall.1", "commit": "a" * 40, "suite": "corpus"}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("target.json", json.dumps(metadata))
        artifacts = [{"id": identifier, "name": "compatibility-recording", "expired": False,
                      "created_at": timestamp} for identifier, timestamp in
                     [(1, "2026-12-13T06:04:00Z"), (2, "2026-12-13T06:05:00Z")]]
        with patch.object(compat.import_run, "get", side_effect=[{"artifacts": artifacts}, archive.getvalue()]) as get:
            self.assertEqual(compat.artifact_payload(123, "2026-12-13T06:03:58Z"), (metadata, None))
            self.assertIn("/artifacts/2/zip", get.call_args.args[0])


if __name__ == "__main__":
    unittest.main()

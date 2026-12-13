# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Missing GitHub log blobs must preserve the job outcome, without counts."""

import importlib.util
import io
import tempfile
import zipfile
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

SPEC = importlib.util.spec_from_file_location("import_run", Path(__file__).resolve().parents[1] / "scripts/import-run.py")
importer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(importer)


class MissingLogsTests(unittest.TestCase):
    @patch.object(importer, "token", return_value="test-token")
    @patch.object(importer.urllib.request, "urlopen")
    @patch.object(importer.urllib.request, "build_opener")
    def test_removed_redirect_blob_has_no_evidence(self, opener, download, _token):
        opener.return_value.open.side_effect = HTTPError(
            "https://api.github.com/logs", 302, "Found", {"Location": "https://example.org/log"}, None)
        download.side_effect = HTTPError("https://example.org/log", 404, "Missing", {}, None)
        self.assertEqual(importer.get("/logs", raw=True), "")
        self.assertEqual(importer.get("/artifact", binary=True), b"")

    @patch.object(importer, "token", return_value="test-token")
    @patch.object(importer.urllib.request, "build_opener")
    def test_missing_metadata_is_still_an_error(self, opener, _token):
        opener.return_value.open.side_effect = HTTPError("https://api.github.com/run", 404, "Missing", {}, None)
        with self.assertRaises(SystemExit):
            importer.get("/run")

    @patch.object(importer, "get")
    def test_failed_job_with_missing_log_stays_failed(self, get):
        get.side_effect = [
            {"name": "compliance", "head_sha": "abc", "head_branch": "ci/compliance"},
            {"jobs": [{"id": 1, "name": "compliance", "status": "completed",
                       "conclusion": "failure", "html_url": "https://example.org/job"}]}, "",
        ]
        _, suites = importer.suites_for_run("example/repo", 1)
        self.assertEqual(suites[0]["status"], "failed")
        self.assertIsNone(suites[0]["passed"])
        self.assertIsNone(suites[0]["failed"])
        self.assertIn("unavailable", suites[0]["notes"])


class ComplianceEvidenceTests(unittest.TestCase):
    def test_green_job_without_summary_is_unverified(self):
        suites = [{"name": "release / compliance / compliance", "status": "passed", "passed": 9,
                   "failed": 0, "skipped": 0, "notes": ""}]
        result = importer.missing_compliance_evidence(suites)[0]
        self.assertEqual(result["status"], "not-run")
        self.assertIsNone(result["passed"])

    @patch.object(importer, "get")
    def test_archive_keeps_logs_without_extracting_other_files(self, get):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("hydrophone/e2e.log", "real output")
            archive.writestr("hydrophone/junit_01.xml", "<testsuite/>")
            archive.writestr("../../e2e.log", "escape")
            archive.writestr("credentials", "not evidence")
        get.side_effect = [{"artifacts": [{"id": 2, "name": "kubernetes-conformance-results", "expired": False}]}, data.getvalue()]
        with tempfile.TemporaryDirectory() as out:
            files = importer.conformance_files("example/repo", 1, out)
            self.assertEqual(len(files), 2)
            self.assertEqual((Path(out) / "evidence/1/hydrophone/e2e.log").read_text(), "real output")
            self.assertFalse((Path(out) / "e2e.log").exists())

    def test_reusable_call_uses_executed_job_and_preserves_case_counts(self):
        run = {"name": "release", "head_sha": "workflow", "head_branch": "main", "html_url": "https://example.org/run"}
        jobs = [{"name": "release / compliance", "status": "skipped", "link": "https://example.org/skipped", "date": "early"},
                {"name": "release / probe / compliance", "status": "passed", "link": "https://example.org/executed", "date": "later"}]
        summary = {"suites": [{"name": "Sonobuoy, quick mode", "status": "passed", "passed": 8, "unit": "tests"}]}
        result = importer.compliance_suites(run, jobs, summary)
        self.assertEqual(result[0], jobs[0])
        self.assertEqual(result[1]["link"], "https://example.org/executed")
        self.assertEqual(result[1]["date"], "later")
        self.assertEqual(result[1]["passed"], 8)
        self.assertEqual(result[1]["unit"], "reported cases")
        jobs[0]["status"] = "passed"
        self.assertEqual(importer.compliance_suites(run, jobs, summary)[-1]["link"], run["html_url"])

    def test_checked_commit_differs_from_workflow_commit(self):
        run = {"name": "compliance", "head_sha": "workflow", "head_branch": "main", "html_url": "https://example.org"}
        summary = {"commit": "image", "version": "v1", "suites": [{"name": "PSS", "status": "passed"}]}
        suite = importer.compliance_suites(run, [], summary)[0]
        self.assertEqual(suite["commit"], "image")
        self.assertEqual(suite["ref"], "v1")


if __name__ == "__main__":
    unittest.main()

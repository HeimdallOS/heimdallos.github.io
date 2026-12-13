# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Missing GitHub log blobs must preserve the job outcome, without counts."""

import importlib.util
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


if __name__ == "__main__":
    unittest.main()

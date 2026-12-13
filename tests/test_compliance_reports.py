# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Backfilling old evidence must not move the latest-result link backwards."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("build", Path(__file__).resolve().parents[1] / "scripts/build.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class LatestReportTests(unittest.TestCase):
    def test_source_run_order_wins_over_import_date(self):
        common = {"version": "v1", "commit": "a" * 40, "suites": [], "scenarios": [], "coverage": {}}
        reports = [dict(common, id="compliance-10", date="2026-12-13T00:00:00Z"),
                   dict(common, id="compliance-20", date="2026-12-12T00:00:00Z")]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            with patch.object(build, "load_reports", return_value=reports), patch.object(build, "REPORTS", source):
                build.build_reports(root / "site")
            redirect = (root / "site/reports/compliance-latest/index.html").read_text()
            self.assertIn('/reports/compliance-20/', redirect)
            self.assertNotIn('/reports/compliance-10/', redirect)


if __name__ == "__main__":
    unittest.main()

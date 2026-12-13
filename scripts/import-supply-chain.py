#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Import a completed supply-chain run and retain current-attempt scan evidence."""
import argparse
import datetime
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "HeimdallOS/heimdall"
WORKFLOWS = {"heimdall-release.yaml", "heimdall-release-verification.yaml", "heimdall-reproducible.yaml", "heimdall-scorecard.yaml"}
LICENSE = "SPDX-License-Identifier: Apache-2.0\nCopyright The HeimdallOS Authors.\n"


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def eligible(run, jobs=None):
    if jobs is not None and not any(job.get("conclusion") != "skipped" for job in jobs):
        return False
    return (run["status"] == "completed" and run["conclusion"] != "skipped"
            and run["event"] != "pull_request" and Path(run["path"]).name in WORKFLOWS)


def current_artifact(artifact, run):
    return (not artifact["expired"] and artifact["size_in_bytes"] <= 50 * 1024 * 1024
            and datetime.datetime.fromisoformat(artifact["created_at"]) >= datetime.datetime.fromisoformat(run["run_started_at"]))


def findings(name, data):
    if name.endswith(".grype.json"):
        return sum(m["vulnerability"]["severity"] in {"High", "Critical"}
                   and m["vulnerability"].get("fix", {}).get("state") == "fixed"
                   for m in data["matches"])
    if name.endswith(".trivy.json"):
        return sum(v["Severity"] in {"HIGH", "CRITICAL"} and bool(v.get("FixedVersion"))
                   for r in data.get("Results", []) for v in r.get("Vulnerabilities", []))
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=int)
    args = parser.parse_args()
    run = api(f"repos/{REPO}/actions/runs/{args.run}")
    jobs = api(f"repos/{REPO}/actions/runs/{args.run}/jobs?per_page=100")["jobs"]
    if not eligible(run, jobs):
        print("No report: not a completed supply-chain execution.")
        return
    report_id = f"supply-chain-{run['id']}-{run['run_attempt']}"
    path = ROOT / "reports" / f"{report_id}.json"
    if path.exists():
        print(f"Already imported {report_id}")
        return
    subprocess.run([sys.executable, str(ROOT / "scripts/import-run.py"), "--repo", REPO,
                    "--run", str(run["id"]), "--version", run["head_branch"],
                    "--id", report_id, "--no-expected", "--title", f"{run['name']} — attempt {run['run_attempt']}",
                    "--notes", "Results belong to this workflow attempt. The version group is its source ref; a failed preparation is not a completed scan or release."], check=True)
    report = json.loads(path.read_text())
    artifacts = api(f"repos/{REPO}/actions/runs/{run['id']}/artifacts?per_page=100")["artifacts"]
    retained = []
    for artifact in artifacts:
        if artifact["name"] not in {"release-security-evidence", "reproducibility-comparison", "scorecard", "release-verification"} or not current_artifact(artifact, run):
            continue
        raw = subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip"])
        target = ROOT / "reports/evidence" / report_id / f"{artifact['name']}.zip"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        target.with_name(target.name + ".license").write_text(LICENSE)
        link = f"/reports/evidence/{report_id}/{target.name}"
        report.setdefault("evidence", []).append({"name": artifact["name"], "link": link})
        retained.append(artifact["name"])
        if artifact["name"] == "scorecard":
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                count = sum(len(run.get("results", [])) for name in archive.namelist() if name.endswith(".sarif")
                            for run in json.loads(archive.read(name)).get("runs", []))
            report["suites"].append({"name": "OpenSSF Scorecard findings", "status": "failed" if count else "passed",
                                     "passed": 0, "failed": count, "skipped": 0, "unit": "SARIF entries",
                                     "link": link, "notes": "Repository-practice findings, not a count of distinct CVEs."})
        if artifact["name"] != "release-security-evidence":
            continue
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for member in archive.infolist():
                if not member.filename.endswith((".grype.json", ".trivy.json")):
                    continue
                if member.file_size > 100 * 1024 * 1024:
                    raise ValueError("scanner document exceeds report size limit")
                count = findings(member.filename, json.loads(archive.read(member)))
                report["suites"].append({"name": Path(member.filename).name, "status": "failed" if count else "passed",
                                         "passed": 0, "failed": count, "skipped": 0, "unit": "fixable HIGH/CRITICAL findings",
                                         "link": link, "notes": "After applicable VEX; other severities remain in the raw evidence."})
    if not retained:
        report["notes"] += " No current-attempt scanner/comparison artifact was available; no scanner or reproducibility verdict is inferred."
    path.write_text(json.dumps(report, indent=2) + "\n")
    path.with_name(path.name + ".license").write_text(LICENSE)
    print(f"Imported {report_id}")


if __name__ == "__main__":
    main()

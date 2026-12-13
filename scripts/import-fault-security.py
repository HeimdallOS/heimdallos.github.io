#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Import a completed scenario, stand, or role-review run and its public verdicts."""
import argparse
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("import_run", ROOT / "scripts/import-run.py")
import_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(import_run)
REPO = "HeimdallOS/heimdall"
ARTIFACTS = {"scenarios": "scenario-report", "redteam": "redteam-report", "agent-role-review": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    args = parser.parse_args()
    run = import_run.get(f"/repos/{REPO}/actions/runs/{args.run}")
    if run["name"] not in ARTIFACTS or run["status"] != "completed":
        raise SystemExit("expected a completed scenarios, redteam, or agent-role-review run")
    report_id = f"{run['name']}-{args.run}-{run['run_attempt']}"
    output = ROOT / "reports" / f"{report_id}.json"
    if output.exists():
        print(f"already imported {report_id}")
        return
    public = None
    artifact_name = ARTIFACTS[run["name"]]
    if artifact_name:
        artifacts = import_run.get(f"/repos/{REPO}/actions/runs/{args.run}/artifacts?per_page=100")["artifacts"]
        artifact = next((a for a in artifacts if a["name"] == artifact_name and not a["expired"]), None)
        if artifact:
            data = import_run.get(f"/repos/{REPO}/actions/artifacts/{artifact['id']}/zip", binary=True)
            if data:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    names = [n for n in archive.namelist() if n.endswith(".json")]
                    if len(names) != 1 or archive.getinfo(names[0]).file_size > 10_000_000:
                        raise SystemExit("expected one bounded public report JSON")
                    public = json.loads(archive.read(names[0]))
    version = (public or {}).get("version", "main")
    notes = "Workflow commit identifies the test harness; image versions are named in the scenario or suite notes."
    if artifact_name and public is None:
        notes += " Public verdict artifact is absent or expired; job status alone does not establish a test pass."
    subprocess.run([sys.executable, str(ROOT / "scripts/import-run.py"), "--run", str(args.run),
                    "--id", report_id, "--version", version, "--no-expected", "--notes", notes], check=True)
    report = json.loads(output.read_text())
    if public:
        report["scenarios"] = public.get("scenarios", [])
        report["suites"].extend(public.get("suites", []))
        report["coverage"] = public.get("coverage", report["coverage"])
    if run["name"] == "agent-role-review":
        report["notes"] += " This is advisory workflow evidence. A green job may have skipped the agent; read its PR comment for the review outcome."
    output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

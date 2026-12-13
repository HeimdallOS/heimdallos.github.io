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
WORKFLOWS = {
    ".github/workflows/heimdall-scenarios.yaml": "scenarios",
    ".github/workflows/heimdall-redteam.yaml": "redteam",
    ".github/workflows/heimdall-role-review.yaml": "agent-role-review",
}


def workflow_key(run):
    # GitHub's run name can contain run-name expressions, including an RC tag.
    name = WORKFLOWS.get(run.get("path", "").split("@", 1)[0])
    if name is None or run["status"] != "completed":
        raise SystemExit("expected a completed scenarios, redteam, or agent-role-review run")
    return name

def current_report(artifacts, name, started_at):
    candidates = [a for a in artifacts if a["name"] == name and not a["expired"]
                  and a.get("created_at", "") >= started_at]
    return max(candidates, key=lambda a: (a["created_at"], a["id"]), default=None)


def publish_recordings(public, artifacts, run_id):
    recordings = {str(a["id"]): a for a in artifacts
                  if a["name"].startswith("recording-") and not a["expired"]}
    for scenario in public.get("scenarios", []):
        url = scenario.get("recording")
        if not url or "/artifacts/" not in url:
            continue
        artifact_id = url.rsplit("/", 1)[-1]
        scenario["recording"] = None
        if artifact_id not in recordings:
            scenario["notes"] += " Recording artifact is unavailable."
            continue
        data = import_run.get(f"/repos/{REPO}/actions/artifacts/{artifact_id}/zip", binary=True)
        if not data:
            scenario["notes"] += " Recording artifact is unavailable."
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [n for n in archive.namelist() if n.endswith(".cast")]
            if len(names) != 1 or archive.getinfo(names[0]).file_size > 50_000_000:
                raise SystemExit("expected one bounded terminal recording")
            recording = archive.read(names[0])
        name = f"run-{run_id}-artifact-{artifact_id}.cast"
        target = ROOT / "content/docs/project/testing" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(recording)
        scenario["recording"] = f"https://heimdallos.github.io/docs/project/testing/{name}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    args = parser.parse_args()
    run = import_run.get(f"/repos/{REPO}/actions/runs/{args.run}")
    workflow = workflow_key(run)
    report_id = f"{workflow}-{args.run}-{run['run_attempt']}"
    output = ROOT / "reports" / f"{report_id}.json"
    if output.exists():
        print(f"already imported {report_id}")
        return
    public = None
    artifact_name = ARTIFACTS[workflow]
    if artifact_name:
        artifacts = import_run.get(f"/repos/{REPO}/actions/runs/{args.run}/artifacts?per_page=100")["artifacts"]
        artifact = current_report(artifacts, artifact_name, run["run_started_at"])
        if artifact:
            data = import_run.get(f"/repos/{REPO}/actions/artifacts/{artifact['id']}/zip", binary=True)
            if data:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    names = [n for n in archive.namelist() if n.endswith(".json")]
                    if len(names) != 1 or archive.getinfo(names[0]).file_size > 10_000_000:
                        raise SystemExit("expected one bounded public report JSON")
                    public = json.loads(archive.read(names[0]))
                publish_recordings(public, artifacts, args.run)
    version = (public or {}).get("version", "main")
    notes = "Workflow commit identifies the test harness; image versions are named in the scenario or suite notes."
    if artifact_name and public is None:
        notes += " Public verdict artifact is absent, expired, or from an earlier run attempt; job status alone does not establish a test pass."
    subprocess.run([sys.executable, str(ROOT / "scripts/import-run.py"), "--run", str(args.run),
                    "--id", report_id, "--version", version, "--no-expected", "--notes", notes], check=True)
    report = json.loads(output.read_text())
    if public:
        report["scenarios"] = public.get("scenarios", [])
        report["suites"].extend(public.get("suites", []))
        report["coverage"] = public.get("coverage", report["coverage"])
    if workflow == "agent-role-review":
        report["notes"] += " This is advisory workflow evidence. A green job may have skipped the agent; read its PR comment for the review outcome."
    output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

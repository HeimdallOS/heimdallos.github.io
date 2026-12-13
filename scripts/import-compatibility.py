#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Import compatibility markers through the canonical run importer."""
import argparse
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("import_run", ROOT / "scripts/import-run.py")
import_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(import_run)
REPO = "HeimdallOS/heimdall"
LICENSE = "SPDX-License-Identifier: Apache-2.0\nCopyright The HeimdallOS Authors.\n"
FIXTURES = "bond custom-cni encryption extensions json6902 kubespan multi-document strategic-merge vip vlan".split()
PAIRS = "upstream-same-heimdall upstream-previous-heimdall heimdall-upstream".split()
COMMANDS = "gen-config apply-config bootstrap health version etcd-snapshot logs dmesg reset-dry-run upgrade-k8s health-after-k8s upgrade-reinstall health-after-upgrade".split()


def expected(suite):
    rows = []
    if suite in ("corpus", "full"):
        rows.extend(("corpus", name) for name in FIXTURES)
    if suite in ("clients", "full"):
        rows.extend((pair, command) for pair in PAIRS for command in COMMANDS)
    if suite in ("ecosystem", "full"):
        rows.extend(("ecosystem", tool + suffix) for tool in ("terraform", "talhelper", "talm")
                    for suffix in ("-generation", ""))
    if suite in ("capi", "full"):
        rows.extend(("ecosystem", command) for command in ("capi-generation", "capi-apply"))
    if not rows:
        raise ValueError("unknown compatibility suite")
    return rows


def scenarios(recording, suite, conclusion, link, recording_url):
    events = [json.loads(line) for line in recording.decode().splitlines()]
    output = "".join(event[2] for event in events[1:] if len(event) == 3 and event[1] == "o")
    states = {}
    for line in output.replace("\r", "").splitlines():
        match = re.fullmatch(r"COMPAT_(START|PASS|UNSUPPORTED) ([\w-]+) ([\w-]+)", line)
        if match:
            action, group, command = match.groups()
            states[(group, command)] = action
        accepted = re.fullmatch(r"COMPAT_ACCEPTED ([\w-]+)", line)
        if accepted:
            states[("corpus", accepted[1])] = "PASS"
    result = []
    for key in expected(suite):
        state = states.get(key)
        verdict, notes = "not-run", "No completed command marker was recorded."
        if state == "PASS":
            verdict, notes = "pass", "The command completed successfully."
        elif state == "UNSUPPORTED":
            if key[1] == "reset-dry-run":
                notes = "This released client has no reset --dry-run flag; no reset was sent."
            else:
                notes = "The previous-minor client refused this server version before upgrading Kubernetes: HeimdallOS/heimdall#123."
        elif state == "START" and conclusion == "failure":
            verdict, notes = "fail", "The command started but did not complete before the job failed."
        if key[0] == "corpus" and verdict == "pass":
            notes = "Client validation and booted-node API acceptance; configured feature operation is not tested."
        if key[1] == "upgrade-reinstall" and verdict == "pass":
            notes = "Reinstallation of the pinned version through the upgrade API, not an OS version transition."
        if key == ("ecosystem", "terraform-generation") and verdict == "pass":
            notes = 'Provider initialization, validation and plan completed; machine configuration is generated during the separate apply check.'
        if key[1].startswith("capi-") and verdict == "pass":
            notes = "Released bootstrap/control-plane providers: configuration generation and apply fallback, not infrastructure lifecycle."
        result.append({"name": ": ".join(key), "verdict": verdict, "notes": notes,
                       "link": link, "recording": recording_url})
    return result


def artifact_payload(run_id, started_at=None):
    artifacts = import_run.get(f"/repos/{REPO}/actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
    candidates = [item for item in artifacts
                  if item["name"] == "compatibility-recording" and not item["expired"]
                  and (started_at is None or item.get("created_at", "") >= started_at)]
    artifact = max(candidates, key=lambda item: (item["created_at"], item["id"])) if candidates else None
    if not artifact:
        return None, None
    data = import_run.get(f"/repos/{REPO}/actions/artifacts/{artifact['id']}/zip", binary=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        def read_one(suffix, limit):
            entries = [entry for entry in archive.infolist() if entry.filename.endswith(suffix)]
            if not entries:
                return None
            if len(entries) != 1 or entries[0].file_size > limit:
                raise ValueError(f"expected one bounded {suffix} artifact")
            return archive.read(entries[0])
        metadata_bytes = read_one(".json", 100_000)
        if metadata_bytes is None:
            return None, None
        metadata = json.loads(metadata_bytes)
        recording = read_one(".cast", 50_000_000)
    if metadata.get("schema") != 1 or not re.fullmatch(r"[0-9a-f]{40}", metadata.get("commit", "")):
        raise ValueError("invalid compatibility metadata")
    if not re.fullmatch(r"v\d+\.\d+\.\d+-heimdall\.\d+", metadata.get("version", "")):
        raise ValueError("invalid tested OS release")
    expected(metadata.get("suite"))
    if recording and re.search(rb"BEGIN [A-Z ]*PRIVATE KEY|client-key-data:|talosconfig:", recording):
        raise ValueError("recording needs private-data review")
    return metadata, recording


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    args = parser.parse_args()
    run = import_run.get(f"/repos/{REPO}/actions/runs/{args.run}")
    if run["status"] != "completed" or run["path"] != ".github/workflows/heimdall-compat.yaml":
        raise SystemExit("expected a completed compatibility workflow")
    identifier = f"compatibility-{args.run}-{run['run_attempt']}"
    output = ROOT / "reports" / f"{identifier}.json"
    if output.exists():
        print(f"already imported {identifier}")
        return
    metadata, recording = artifact_payload(args.run, run["run_started_at"])
    metadata = metadata or {"version": "main", "commit": run["head_sha"]}
    name = identifier + ".cast"
    relative = "content/docs/how-to/move-from-talos/" + name
    recording_url = "https://heimdallos.github.io/docs/how-to/move-from-talos/" + name
    rows = scenarios(recording, metadata["suite"], run["conclusion"], run["html_url"], recording_url) if recording else []
    notes = "Pinned compatibility checks; command-level results and limitations follow."
    if not recording:
        notes = "No command recording with tested-version metadata is available; job status does not establish compatibility."
    subprocess.run([sys.executable, str(ROOT / "scripts/import-run.py"), "--run", str(args.run),
                    "--id", identifier, "--version", metadata["version"], "--commit", metadata["commit"],
                    "--no-expected", "--notes", notes], check=True)
    report = json.loads(output.read_text())
    report["scenarios"] = rows
    output.write_text(json.dumps(report, indent=2) + "\n")
    Path(str(output) + ".license").write_text(LICENSE)
    if recording:
        target = ROOT / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(recording)
        Path(str(target) + ".license").write_text(LICENSE)


if __name__ == "__main__":
    main()

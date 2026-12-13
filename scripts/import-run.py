#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Turn GitHub Actions runs into a test report for the website.

Each job of each given run becomes a suite in the report. The script reads the
job log to count results where it knows the format (go test packages,
govulncheck and osv-scanner findings); otherwise the counts stay empty.
Suites that the release pipeline is expected to run but that no job ran are
added as "not-run", so the report shows what was not checked.

A run of the compliance workflow leaves a compliance-summary artifact with
the results of the conformance tests and the security benchmarks. When a run
has one, its suites replace the job's own entry, and the version and commit
default to the ones the run checked.

    scripts/import-run.py --version main --run 48675045984 --run 48663731966
    scripts/import-run.py --version v1.14.0 --run "$GITHUB_RUN_ID" \\
        --scenario "First cluster in QEMU|pass|https://.../first-cluster.cast"
    scripts/import-run.py --run 48771044785 --id compliance-48771044785 --no-expected

The token comes from GH_TOKEN or GITHUB_TOKEN, or from `gh auth token`.
The report format is described in reports/README.md.
"""

import argparse
import datetime
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://api.github.com"
SCHEMA_VERSION = 1

# Suites that a release is checked with. A suite here that no job ran is listed
# as not run. Keys are matched against "<workflow> / <job>" in lower case.
EXPECTED = [
    ("unit tests", "build-and-test / build"),
    ("QEMU cluster tests", "e2e-qemu"),
    ("Kubernetes conformance", "conformance"),
    ("upgrade and rollback", "upgrade"),
    ("govulncheck", "security / govulncheck"),
    ("osv-scanner", "security / osv-scanner"),
    ("CodeQL", "security / codeql"),
]

STATUS = {"success": "passed", "failure": "failed", "cancelled": "cancelled",
          "skipped": "skipped", "timed_out": "failed", "neutral": "passed"}

COMPLIANCE_ARTIFACT = "compliance-summary"
COMPLIANCE_FORMAT = "heimdall-compliance/1"

GO_PACKAGE = re.compile(r"(?:^|\s)(ok|FAIL|\?)\s*\t(\S+/\S+)", re.M)
GOVULN = re.compile(r"Your code is affected by (\d+) vulnerabilit")
GOVULN_NONE = re.compile(r"No vulnerabilities found")
OSV = re.compile(r"Total \d+ packages? affected by (\d+) known vulnerabilit")
OSV_NONE = re.compile(r"No issues found")


def token():
    for name in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    return subprocess.run(["gh", "auth", "token"], check=True, capture_output=True, text=True).stdout.strip()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(path, raw=False, binary=False):
    req = urllib.request.Request(API + path, headers={
        "Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
        "User-Agent": "heimdallos-import-run"})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=60) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 307) and (raw or binary):
            # Logs and artifacts are served from blob storage, which rejects the API token.
            try:
                with urllib.request.urlopen(e.headers["Location"], timeout=120) as resp:
                    data = resp.read()
                    return data if binary else data.decode("utf-8", "replace")
            except urllib.error.HTTPError as download_error:
                if download_error.code in (404, 410):
                    return b"" if binary else ""
                raise SystemExit(f"GitHub download {path}: HTTP {download_error.code}") from download_error
        if e.code in (404, 410) and (raw or binary):
            return b"" if binary else ""  # logs or artifacts expired
        raise SystemExit(f"GitHub API {path}: HTTP {e.code} {e.reason}")
    if binary:
        return data
    return data.decode("utf-8", "replace") if raw else json.loads(data)


def codeql_results(repo, sha, ref):
    """Number of CodeQL results for the commit, from the code scanning API.
    Reading it needs the security_events permission; without it the count
    stays empty."""
    try:
        analyses = get(f"/repos/{repo}/code-scanning/analyses?tool_name=CodeQL&ref=refs/heads/{ref}&per_page=100")
    except SystemExit:
        return None
    for a in analyses:
        if a.get("commit_sha") == sha:
            return a.get("results_count")
    return None


def count_from_log(log):
    """Return (passed, failed, skipped, unit, note) for formats we recognise."""
    packages = GO_PACKAGE.findall(log)
    if packages:
        seen = {}
        for result, pkg in packages:
            seen[pkg] = result
        results = list(seen.values())
        return (results.count("ok"), results.count("FAIL"), results.count("?"), "Go packages",
                "Skipped packages have no test files.")
    if m := GOVULN.search(log):
        return None, int(m.group(1)), None, "vulnerabilities", "Reachable known vulnerabilities reported by govulncheck."
    if GOVULN_NONE.search(log):
        return None, 0, None, "vulnerabilities", ""
    if m := OSV.search(log):
        return None, int(m.group(1)), None, "vulnerabilities", "Known vulnerabilities in dependencies reported by osv-scanner."
    if OSV_NONE.search(log):
        return None, 0, None, "vulnerabilities", ""
    return None, None, None, "", ""


def suites_for_run(repo, run_id):
    run = get(f"/repos/{repo}/actions/runs/{run_id}")
    jobs = get(f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]
    suites = []
    for job in jobs:
        if job["status"] != "completed":
            status = "in-progress"
        else:
            status = STATUS.get(job["conclusion"], job["conclusion"] or "failed")
        log = get(f"/repos/{repo}/actions/jobs/{job['id']}/logs", raw=True) if job["status"] == "completed" else ""
        passed, failed, skipped, unit, note = count_from_log(log)
        if job["status"] == "completed" and not log:
            note = "The job log is unavailable; no counts can be recovered from it."
        if "codeql" in job["name"].lower() and status == "passed":
            failed = codeql_results(repo, run["head_sha"], run["head_branch"])
            if failed is not None:
                unit = "findings"
                note = ("The analysis finished, and its findings for this commit are listed in the "
                        "repository's Security tab. Findings count as failures here, as they do for the other scanners.")
                if failed:
                    status = "failed"
        suites.append({
            "name": f'{run["name"]} / {job["name"]}',
            "status": status,
            "passed": passed, "failed": failed, "skipped": skipped, "unit": unit,
            "link": job["html_url"],
            "commit": run["head_sha"], "ref": run["head_branch"],
            "date": job.get("completed_at") or job.get("started_at"),
            "notes": note,
        })
    return run, suites


def compliance_summary(repo, run_id):
    """The summary.json of the run's compliance-summary artifact, or None
    when the run has none (it is not a compliance run, or the artifact expired)."""
    artifacts = get(f"/repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
    artifact = next((a for a in artifacts if a["name"] == COMPLIANCE_ARTIFACT and not a["expired"]), None)
    if not artifact:
        return None
    archive = get(f"/repos/{repo}/actions/artifacts/{artifact['id']}/zip", binary=True)
    if not archive:
        return None
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        summary = json.loads(z.read("summary.json"))
    if summary.get("format") != COMPLIANCE_FORMAT:
        raise SystemExit(f"run {run_id}: {COMPLIANCE_ARTIFACT} has format {summary.get('format')!r}, "
                         f"this script reads {COMPLIANCE_FORMAT!r}")
    return summary



def conformance_files(repo, run_id, out):
    """Retain only raw test logs and JUnit from the dedicated public artifact."""
    artifacts = get(f"/repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
    artifact = next((a for a in artifacts if a["name"] == "kubernetes-conformance-results" and not a["expired"]), None)
    if not artifact:
        return []
    archive = get(f"/repos/{repo}/actions/artifacts/{artifact['id']}/zip", binary=True)
    if not archive:
        return []
    files = []
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for item in z.infolist():
            relative = pathlib.PurePosixPath(item.filename)
            if relative.is_absolute() or ".." in relative.parts or item.is_dir():
                continue
            if relative.name != "e2e.log" and not re.fullmatch(r"junit.*\.xml", relative.name):
                continue
            target = pathlib.Path(out) / "evidence" / str(run_id) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(item))
            target.with_name(target.name + ".license").write_text(
                "SPDX-License-Identifier: Apache-2.0\nCopyright The HeimdallOS Authors.\n", encoding="utf-8")
            files.append({"name": f"{run_id}: {relative}", "link": f"/reports/evidence/{run_id}/{relative}"})
    return files


def compliance_suites(run, job_suites, summary):
    """Replace the job entry of a compliance run with one suite per check.

    The job's own status says only whether the conformance tests passed, so
    the suites from the summary carry the counts. Each suite links to the job
    log, where the tool output is."""
    candidates = [s for s in job_suites
                  if s["name"].endswith(f"/ {summary.get('job', 'compliance')}") and s["status"] != "skipped"]
    # Reusable calls can leave a skipped sibling with the same final job name.
    # If several calls executed, link the run instead of guessing the source.
    job = candidates[0] if len(candidates) == 1 else None
    others = [s for s in job_suites if s is not job]
    context = summary.get("context") or {}
    cluster = summary.get("cluster") or {}
    setup = (f"Checked on {cluster.get('controlplanes', '?')} control planes and {cluster.get('workers', '?')} "
             f"workers in QEMU, Kubernetes {context.get('kubernetes', '?')}, installer {context.get('installer', '?')}.")
    suites = []
    for s in summary["suites"]:
        unit = s.get("unit", "")
        notes = s.get("notes", "")
        if "Sonobuoy" in s["name"] and unit == "tests":
            unit = "reported cases"
            notes += " Sonobuoy counts include suite lifecycle hooks, not only selected e2e tests."
        suites.append({
            "name": f'{run["name"]} / {s["name"]}',
            "status": s["status"],
            "passed": s.get("passed"), "failed": s.get("failed"), "skipped": s.get("skipped"),
            "unit": unit,
            "link": job["link"] if job else run["html_url"],
            "commit": summary.get("commit") or run["head_sha"], "ref": summary.get("version") or run["head_branch"],
            "date": job["date"] if job else run.get("updated_at"),
            "notes": f'{notes} {setup}'.strip(),
        })
    return others + suites



def missing_compliance_evidence(suites):
    """A successful job is not evidence that its test commands ran."""
    for suite in suites:
        if suite["name"].endswith("/ compliance"):
            if suite["status"] == "passed":
                suite["status"] = "not-run"
            suite.update(passed=None, failed=None, skipped=None, unit="")
            suite["notes"] += " No compliance summary artifact is available; test outcomes are unverified."
    return suites


def parse_scenario(text):
    parts = (text.split("|") + ["", "", "", ""])[:5]
    name, verdict, recording, link, notes = (p.strip() for p in parts)
    if verdict not in ("pass", "fail", "not-run"):
        raise SystemExit(f"--scenario {text!r}: verdict must be pass, fail or not-run")
    return {"name": name, "verdict": verdict, "recording": recording or None,
            "link": link or None, "notes": notes}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default="HeimdallOS/heimdall")
    parser.add_argument("--run", action="append", default=[], help="workflow run ID; repeat for several runs")
    parser.add_argument("--version", help="release tag, or a branch name for unreleased code; "
                        "defaults to the version a compliance run checked")
    parser.add_argument("--commit", help="commit the report is about; defaults to the commit of the first run")
    parser.add_argument("--id", help="report ID and file name; defaults to <date>-<version>-<commit>")
    parser.add_argument("--title")
    parser.add_argument("--notes", default="")
    parser.add_argument("--scenario", action="append", default=[], help="name|verdict|recording URL|details URL|notes")
    parser.add_argument("--coverage", type=float, help="statement coverage in percent")
    parser.add_argument("--coverage-link")
    parser.add_argument("--no-expected", action="store_true", help="do not add not-run entries for expected suites")
    parser.add_argument("--out", default=str(ROOT / "reports"))
    args = parser.parse_args()

    suites, first, checked = [], None, None
    evidence = []
    for run_id in args.run:
        run, run_suites = suites_for_run(args.repo, run_id)
        first = first or run
        summary = compliance_summary(args.repo, run_id)
        if summary:
            run_suites = compliance_suites(run, run_suites, summary)
            checked = checked or summary
            evidence.extend(conformance_files(args.repo, run_id, args.out))
        else:
            run_suites = missing_compliance_evidence(run_suites)
        suites.extend(run_suites)

    # A compliance run checks images built from an earlier commit, so the
    # report is about that commit, not the one the workflow ran from.
    version = args.version or (checked or {}).get("version")
    if not version and first and (first.get("name") == "compliance" or any(s["name"].endswith("/ compliance") for s in suites)):
        version = first["head_branch"]
    if not version:
        raise SystemExit("give --version; no compliance run named the version it checked")

    if not args.no_expected:
        names = [s["name"].lower() for s in suites]
        for label, key in EXPECTED:
            if not any(key in n for n in names):
                suites.append({"name": label, "status": "not-run", "passed": None, "failed": None,
                               "skipped": None, "unit": "", "link": None,
                               "notes": "No job in this report ran this suite."})

    commit = args.commit or (checked or {}).get("commit") or (first["head_sha"] if first else None)
    if not commit:
        raise SystemExit("give --run or --commit")
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    date = now.isoformat().replace("+00:00", "Z")
    report_id = args.id or f"{now:%Y-%m-%d}-{re.sub(r'[^A-Za-z0-9.-]+', '-', version)}-{commit[:7]}"
    report = {
        "schema": SCHEMA_VERSION,
        "id": report_id,
        "title": args.title or f"{version} at {commit[:7]}",
        "version": version,
        "repository": args.repo,
        "commit": commit,
        "date": date,
        "runs": [f"https://github.com/{args.repo}/actions/runs/{r}" for r in args.run],
        "notes": args.notes,
        "suites": suites,
        "evidence": evidence,
        "scenarios": [parse_scenario(s) for s in args.scenario],
        "coverage": {"percent": args.coverage, "link": args.coverage_link},
    }
    out = pathlib.Path(args.out) / f"{report_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} with {len(suites)} suites", file=sys.stderr)


if __name__ == "__main__":
    main()

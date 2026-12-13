#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Propose compatibility reports and explicitly dispatch their site validation."""
import json
import os
from pathlib import Path
import subprocess

SITE = "HeimdallOS/heimdallos.github.io"
SOURCE = "HeimdallOS/heimdall"


def command(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def main():
    requested = os.environ.get("COMPAT_RUN_ID", "")
    if requested:
        if not requested.isdecimal():
            raise SystemExit("run_id must be numeric")
        rows = [json.loads(command("gh", "run", "view", requested, "-R", SOURCE,
                                   "--json", "databaseId,status,attempt"))]
    else:
        rows = json.loads(command("gh", "run", "list", "-R", SOURCE, "--workflow", "heimdall-compat.yaml",
                                  "--limit", "50", "--json", "databaseId,status,attempt"))
    command("git", "config", "user.name", "HeimdallOS report bot")
    command("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    command("gh", "auth", "setup-git")
    for row in rows:
        if row["status"] != "completed":
            continue
        jobs = json.loads(command("gh", "api", f"repos/{SOURCE}/actions/runs/{row['databaseId']}/attempts/{row['attempt']}/jobs"))["jobs"]
        if not any(job["name"] in ("check", "corpus") and job["conclusion"] != "skipped" for job in jobs):
            continue
        identifier = f"compatibility-{row['databaseId']}-{row['attempt']}"
        branch = "reports/" + identifier
        if (Path("reports") / (identifier + ".json")).exists():
            continue
        exists = command("git", "ls-remote", "origin", "refs/heads/" + branch)
        if not exists:
            command("git", "checkout", "-b", branch)
            command("python3", "scripts/import-compatibility.py", str(row["databaseId"]))
            command("git", "add", "reports", "content/docs/how-to/move-from-talos")
            command("git", "commit", "-s", "-m", "docs(reports): import compatibility checks", "-m", "Assisted-by: LLM")
            command("git", "push", "origin", "HEAD:refs/heads/" + branch)
            command("git", "checkout", "-")
        proposals = json.loads(command("gh", "pr", "list", "-R", SITE, "--head", branch,
                                       "--state", "all", "--json", "number"))
        if not proposals:
            command("gh", "pr", "create", "-R", SITE, "--base", "main", "--head", branch,
                    "--title", "docs(reports): import compatibility checks",
                    "--body", "Publish the completed compatibility run with command-level evidence. Unsupported or unexecuted commands remain not-run; configuration acceptance does not establish feature operation.")
        checks = json.loads(command("gh", "run", "list", "-R", SITE, "--workflow", "site.yaml",
                                    "--branch", branch, "--limit", "1", "--json", "databaseId"))
        if not checks:
            command("gh", "workflow", "run", "site.yaml", "-R", SITE, "--ref", branch)


if __name__ == "__main__":
    main()

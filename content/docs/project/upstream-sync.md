---
title: How HeimdallOS follows Talos Linux
description: An upstream release base, a small patch series, and weekly conflict reports.
weight: 25
verified: v1.15.0-heimdall.1-103-g177ad8654, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS follows Talos Linux by carrying its patches on an upstream release
base. The upstream kernel, siderolabs/pkgs package base, default kubelet image
and talosctl remain in use. HeimdallOS adds open service replacements, fixes and
public checks, with its own build, signing and release pipeline.

## Implementation status

The implementation in [PR 108](https://github.com/HeimdallOS/heimdall/pull/108)
is awaiting a passing full build and unit suite. Its twelve tooling tests pass,
but three Go test groups fail on error-message expectations. See the
[validation report](/reports/upstream-sync-validation-49065877012/).
The weekly schedule described below is not installed on the default branch yet.
The recorded main trial below was dispatched from the implementation branch.

## The current base

The versioned base is commit `60990b12d8c5914b9ae0cdfd45632d81d3342342`. It is
untagged. The coordinator chose to retain it until stable `v1.15.0` appears;
`v1.15.0-rc.0` and other prereleases are excluded. Later stable patch tags on
`release-1.15` are processed in numeric order. New minor lines require a policy
update.

## Weekly trial and release proposals

Each Monday at 06:23 UTC, `heimdall-upstream` discovers stable tags and tries our
series against the newest upstream main commit. The main trial uses a temporary
worktree and never publishes a branch. Its JSON and Markdown artifacts list
every patch, original commit-message rationale, files touched and outcome.

A conflict is reported with its filenames. The trial then omits that patch and
continues; later successful applications are marked `clean-after-omission`
because their dependencies need review. A matching upstream patch ID identifies
a local patch already supplied upstream. Other drops require an exact commit
and reason in `skip.yaml`. Empty applications without that evidence need review.

For a stable tag, real replay stops at the first conflict and opens a draft on
`heimdall/<tag>`. Complete candidates advance the versioned base on that branch.
The bot first checks author sign-offs and licenses, then dispatches build and
unit tests followed by QEMU, one runner job at a time;
a waiting release takes priority. Missing or failing validation leaves the PR
draft with its result. A missing author sign-off keeps the proposal draft; the bot does not invent
another author's attestation. The bot never merges proposals.

Candidate branches are immutable. Retrying reuses the ledger and PR, including
closed proposals. Keep an unmerged branch until its proposal is resolved.
No upstream paths are excluded from the base. Our patches preserve authorship
and sign-offs and add the bot's sign-off when replayed.

## Recorded trial

A development-pod trial on 13 December 2026 applied **49 patches cleanly**,
touching **694 distinct files**, onto upstream main
`322dbaec6899773660400d44b533c0038314f0f7`. This proves patch applicability only;
it is not a build, boot or compatibility result. An earlier snapshot had 48
patches and 692 files; the added scorecard patch accounts for the difference.

The recorded command, run from the repository checkout, was:

```sh
python3 hack/heimdall/upstream/sync.py --branch main --dry-run --output /tmp/w3-sync-series-check/upstream-trial-final.json
```

```text
49 patches; 694 distinct files touched
{"clean": 49}
```

![Recorded patch-series trial](trial.gif)

Download the [terminal recording](trial.cast) and
[full patch report](patch-series.json). The
[workflow report](/reports/upstream-trial-49062016792/) comes from an explicit
Actions dispatch. Scheduled workflows had not fired since 11 December; a cron
configuration alone is not evidence of execution.

## Which patches cost the most

The report sorts patches by the number of files they touch. This measures the
surface to review when rebasing, not actual conflict severity. A file can occur
in several patches, so per-patch counts do not sum to the distinct-file total.
Merge resolutions are retained without counting topic commits twice.

| Patch | Files touched |
| --- | ---: |
| Remove the Talos hypervisor | 426 |
| Node diagnostics | 32 |
| Security stand | 30 |
| Replace default Sidero service contacts and links | 26 |
| In-cluster discovery design and certificate | 22 |
| Code style | 22 |
| kubectl node API | 20 |

The hypervisor removal is a carried patch, not a separate kernel or package
base. The patch removes the feature because its tests were unstable and its VM
shutdown step affected even nodes without VMs. Virtualization remains available
through KubeVirt/Cozystack, with an optional system extension planned for nodes
that need it. Its size makes it the largest review
surface in this snapshot. Each patch's original reason and full file list are
in the JSON report; commit messages still need human review for adequate reasons.

## Running and verifying a trial

Use a full Git checkout, Python 3.9 or newer, network access to upstream and a
configured Git author identity. Run the recorded command above, choosing an
output directory that exists. Or dispatch `heimdall-upstream` with `branch=main`
and `dry_run=true`. Compare the source and target commits in the report, then
review every `needs-changes` and `clean-after-omission` row.

The temporary worktree is removed automatically. Delete the output JSON and
Markdown files to undo a local trial. Publication requires a stable-tag run;
main trials cannot publish. A daily site importer proposes `/reports` entries
from completed main-branch workflow runs, without treating applicability as an
OS test verdict.

## Troubleshooting

A missing stable tag produces a waiting notice and still runs the main trial.
A conflict produces a report, not a failed reporting job. A Git or authentication
error fails the job; inspect the log before treating its artifact as complete.
If a validation workflow is absent from the candidate, the PR remains draft and
lists that missing check. Resolve it before merging.

## Frequently asked questions

### Does HeimdallOS replace the upstream kernel or package base?

No. Own-package-base work remains parked as a fallback if upstream licensing
changes. It is not part of this release model.

### Does the bot import upstream main commits into HeimdallOS main?

No. Main is a trial target. Stable release tags are the bases for actual proposals.

### Are AI credentials required?

No. The inventory and replay are deterministic. Actions uses GITHUB_TOKEN;
explicit validation dispatch also needs actions-write permission.

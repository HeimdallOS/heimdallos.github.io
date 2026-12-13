---
title: OpenSSF security assessments
description: Read the Scorecard results and distinguish automated repository checks from the Best Practices application.
weight: 65
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

OpenSSF Scorecard checks repository practices such as token permissions and dependency pinning. HeimdallOS publishes its SARIF results so that users can inspect findings as well as the workflow's completion status. A successful workflow means the assessment ran; it does not mean every practice passed.

## First assessment

The [13 December PR run](https://github.com/HeimdallOS/heimdall/actions/runs/49058859068) completed and uploaded SARIF to GitHub code scanning. Its [saved SARIF](scorecard.sarif) contains 304 result entries:

| Category | Result entries |
| --- | ---: |
| Token permissions | 163 |
| Pinned dependencies | 130 |
| Binary artifacts | 10 |
| Vulnerabilities | 1 |

These are scanner observations, not 304 confirmed exploitable vulnerabilities. Some findings refer to inherited workflows that HeimdallOS does not run. New supply-chain workflows pin their actions to commit digests, keep workflow permissions read-only, and grant write permissions only to the jobs that need them. Findings in other workflows remain visible for their owners to assess.

## Runs and retained evidence

`heimdall-scorecard.yaml` runs weekly on Sunday at 05:17 UTC and supports manual dispatch on `main`. The default GitHub token is sufficient; no additional repository secret is required. Each completed assessment stores a `scorecard` artifact for 30 days and uploads SARIF to code scanning. Default-branch runs also publish the results used by the README badge.

The upstream action accepts PR assessment but rejects `workflow_dispatch` on a feature branch. The [branch dispatch](https://github.com/HeimdallOS/heimdall/actions/runs/49058873152) failed with `Only the default branch main is supported.` Dispatch on `main` after the workflow is merged. Scheduled execution must be checked separately from a successful manual run.

## Best Practices application

The Best Practices badge is a separate application. The repository's `docs/process/openssf-best-practices.md` is a worksheet for the maintainer, with links to evidence and unanswered questions about developer expertise, response history and remediation. A Scorecard run does not award that badge, and the worksheet does not claim that it has been awarded.

## Frequently asked questions

### Why does a green workflow have findings?

The workflow successfully collected and uploaded the assessment. Inspect the SARIF entries to judge the practices it checked.

### Does the badge verify a downloaded release?

No. Release signatures, SBOM attestations and build provenance require artifact-specific verification. Scorecard assesses repository practices.

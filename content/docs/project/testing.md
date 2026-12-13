---
title: How HeimdallOS is tested
description: What inventory, unit tests, QEMU scenarios, security attacks, formal models, and compliance checks prove, and where to read their results.
weight: 30
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS combines code checks with tests on running clusters because a passing unit test cannot show that a node boots or that a cluster survives losing its etcd leader. The [test reports](/reports/) name the commit and workflow behind each result. A missing run is shown as not run; a scheduled workflow is not evidence that a check passed.

## What each check covers

| Check | What it establishes | Limit |
|---|---|---|
| Feature inventory | Maps API methods, configuration fields, controllers, resources, and commands to tests | An inventory entry alone does not prove that the feature works |
| Unit tests and linters | Exercise functions, check race conditions where enabled, and check code and license rules | They do not boot the operating system |
| QEMU end-to-end tests | Boot real nodes and exercise their APIs and Kubernetes | Nested virtual machines do not cover every physical device |
| Fault scenarios | Run workloads while nodes lose power, network connectivity, storage space, or configuration | Each verdict applies to the recorded topology and faults |
| Security stand | Tests authentication, authorization, secret exposure, and workload isolation on release images | A round with no findings is not a proof of absence of vulnerabilities |
| Formal verification | Checks the stated invariants of bounded models, including reset quorum decisions | The model's assumptions and correspondence to code remain review obligations |
| Compliance and conformance | Compare cluster behavior or configuration with a named test suite | Certification requires the corresponding completed run and evidence |

The [source inventory](https://github.com/HeimdallOS/heimdall/blob/main/tests/inventory/inventory.yaml) records the surfaces under test. Formal verification reports are included in [the report index](/reports/); each names its model, configuration, expected outcome, and explored states. An expected counterexample tests whether the model detects a known unsafe behavior.

## A recorded fault run

The [scenario report](/reports/2026-12-13-v1.15.0-dev.8-832b170/) preserves both passes and failures. The [12 December scenario run](https://github.com/HeimdallOS/heimdall/actions/runs/48977274753) tested v1.15.0-dev.8. The `etcd.partition` and `storage.ephemeral-full` scenarios passed. Six scenarios failed: bad-patch rollback, etcd member loss, etcd quorum loss, reboot under load, KubeSpan NAT, and upgrade rollback. These results do not describe the later heimdall.1 release.

![Etcd partition scenario on v1.15.0-dev.8](etcd-partition.gif)

The [etcd partition recording](etcd-partition.cast) comes from that run. It records the cluster operations and invariant checks. The scenario runner also saves a verdict, probe measurements, and node logs. The faults and runner are being reviewed in [PR #50](https://github.com/HeimdallOS/heimdall/pull/50); the results below distinguish corrected tests from an operating-system defect.

The [heimdall.1 rerun](/reports/scenarios-49060938180-1/) failed two checks: the network patch did not disconnect the node, and the writer stalled through the QEMU proxy during an etcd partition. Kubelet try rollback passed. Direct API and web probes stayed available throughout the partition, and all acknowledged writes survived. These results motivated corrections to the harness; they do not establish that the corrected scenarios pass.

A [second configuration run](https://github.com/HeimdallOS/heimdall/actions/runs/49063778438) identified an operating-system defect in heimdall.1: `LinkConfig` with `up: false` was accepted, but merging it with the DHCP link specification kept the interface up. The node still answered its API thirty seconds later. [Issue #121](https://github.com/HeimdallOS/heimdall/issues/121) tracks the defect and its regression test. The scenario is quarantined against the affected release, with an explicit manual run available to reproduce it; the successful kubelet rollback does not imply that network rollback passed.

![The network patch is accepted but the node still answers](link-down-heimdall-1.gif)

This excerpt shows steps 7–9 of the [complete configuration recording](link-down-heimdall-1.cast). It records the affected release, not a validation of the proposed fix.

A failure can expose an operating-system defect or a mistaken test. In this run, rebooting a worker failed when the client tried to fetch a kubeconfig from the worker API, which only serves kubeconfigs on control plane nodes. The useful result is the reproducible failure and its cause, not a green badge obtained by relaxing an invariant.

## Faults rerun on heimdall.1

The [full rerun report](/reports/scenarios-49069168637-3/) uses direct control-plane API endpoints for its writer. The QEMU proxy had retained a failed backend during a partition, creating an apparent write outage while the cluster remained available. The corrected writer retries the same object through another control plane; it does not relax the thirty-second write-gap bound.

| Scenario | Live result | What changed or remains wrong |
|---|---|---|
| `config.bad-patch-rollback` | Fail; quarantined with issue #121 | Correct multi-document patches exposed the OS link-merge defect described above; a fixed published image still needs a live check |
| `etcd.member-loss` | Pass | Writer routing corrected; all 3068 acknowledged writes survived, with a maximum gap of 2.2 seconds |
| `etcd.partition` | Pass | Direct writer endpoints removed the proxy-induced outage; API and web availability remained 100% |
| `etcd.quorum-loss` | Pass | The harness waits for membership state `joining` before recovery; restoration retained all 1892 expected writes and dropped 150 writes made after the snapshot, as expected |
| `lifecycle.reboot-under-load` | Pass | Worker operations fetch kubeconfig through a reachable control-plane endpoint; every node rebooted in turn under the original availability and write-gap bounds |
| `network.kubespan-nat` | Pass | An owned, pinned HeimdallOS discovery service replaces the unsupported legacy discovery configuration; peer recovery, firewall hits and pod reachability passed, including a worker reboot |
| `upgrade.rollback` | Pass | Worker routing and workload readiness corrected; all nodes upgraded from dev.8 to heimdall.1, then one control plane and one worker rolled back; all 2894 writes survived, maximum gap 1.2 seconds |
| `storage.ephemeral-full` | Pass | The first attempt was interrupted during cluster startup; retry on the same runner removed the leftover cluster, then completed the unchanged disk-fill and recovery checks |

The [short PR-path run](/reports/scenarios-49073511280-1/) also passed partition and reboot-under-load, including report generation and cleanup. The [next short run](/reports/scenarios-49082588711-1/) passed again after KubeSpan quarantine was removed.

The member-loss case completed before the run was cancelled to give a queued release job priority. GitHub reused that successful case when the remaining jobs resumed. Each scenario's recording and timestamps identify when its evidence was collected.

## Security evidence

The [13 December deterministic round](https://github.com/HeimdallOS/heimdall/actions/runs/49057973309) completed successfully against v1.15.0-heimdall.1. It recorded 78 passes, four informational checks, no errors, and no findings across 82 attempts. The agent did not run. Its [report](/reports/2026-12-13-v1.15.0-heimdall.1-6026b1b/) records the workflow outcome.

The security stand creates disposable QEMU clusters and runs deterministic attacks against their node and Kubernetes APIs. Detailed findings remain private until a fix ships. Public reports contain counts and outcomes; encrypted artifacts are for the maintainers listed as recipients.

The [candidate round](/reports/redteam-49068082220-1/) reproduced the same deterministic result and recorded both tested images explicitly: `ghcr.io/heimdallos/imager:v1.15.0-heimdall.1` and `ghcr.io/heimdallos/installer:v1.15.0-heimdall.1`. The agent was skipped without a token, and cluster cleanup passed. To reproduce this check, dispatch `heimdall-redteam.yaml` with `round=rc` and `release_tag=v1.15.0-heimdall.1`. A supplied candidate must already be published as a prerelease of the newest HeimdallOS line. The workflow also detects candidates published by the release workflow, including releases created with `GITHUB_TOKEN`.

Agent exploration is additional coverage. Provider failures are failed agent suites; reaching the time budget produces a skipped suite with partial attempt counts. An attempt count is not a count of passing security checks. Without a configured provider token, deterministic checks must still run and the report must state that the agent was skipped. The [security stand design](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0003-security-stand.md) describes the threat models and handling of findings.

## Advisory PR reviews

[The role-review workflow](https://github.com/HeimdallOS/heimdall/pull/104) provides agent-proof role reviews. Security and SRE cover node API, machine configuration, installer, reset, upgrade, and boot changes. Red-team covers workflow and tooling changes. Maintainer covers other changes above 200 changed lines.

The [manual no-token run](https://github.com/HeimdallOS/heimdall/actions/runs/49058904884) completed successfully and posted one comment on the PR. A [second run](/reports/agent-role-review-49061028651-1/) updated that same comment:

> Selected roles: red-team.
>
> Skipped: neither agent token is configured. Deterministic CI still runs.

With a token, the review uses Claude Code or Copilot CLI. It accepts a finding only when its quoted source matches the named file and line at the reviewed commit. This checks the evidence location, not the truth of the model's conclusion. Review failures and findings are advisory. Forks do not receive provider secrets.

The [expanded role-selection run](/reports/agent-role-review-49068061266-1/) selected maintainer, red-team, security and SRE together for PR #50 and updated one advisory comment. Installer and image-builder sources, reset and boot entry points, and overlapping security/tooling paths are covered by the selector. Invalid provider output is reported as an unavailable review, with no verdict.

## Where checks run

Builds, tests, and linters run on Linux development pods or CI runners. QEMU jobs use runners with KVM and destroy their test clusters afterward. Pull-request checks provide fast feedback; full fault scenarios and deterministic security rounds are intended to run nightly. Weekly and release-candidate checks add agent exploration.

Read the workflow's actual run before relying on its schedule. Scheduled workflows had stopped firing in December; manual dispatch is needed to verify them. Release jobs take priority over fault and security experiments on shared runners.

| Workflow | Intended schedule | Manual dispatch |
|---|---|---|
| `heimdall-scenarios.yaml` | Full nightly set at 01:17 UTC; a short set selected by PR paths | `scenarios` is a regular expression over IDs; an explicit pattern can reproduce quarantined checks |
| `heimdall-redteam.yaml` | Deterministic checks nightly at 01:17 UTC; agent exploration Sunday at 03:17 UTC and on release candidates | `round=nightly`, `weekly` or `rc`; weekly and RC agent rounds select only the newest line |
| `heimdall-role-review.yaml` | Advisory review on PR changes | Set `pr` to the pull-request number |

Agent rounds allow 60 minutes and default to `claude-sonnet-5-5`. They use Claude Code when its token is configured, otherwise Copilot CLI, and skip agent work when neither token is present. The live runs above verify the skip mode; authenticated provider calls remain unverified.

## Publishing a result

The site's `import-fault-security` workflow checks completed scenario, security stand, and role-review runs hourly. It uses `scripts/import-run.py` for job evidence and adds the public verdict artifact when one exists. It opens a report PR for review; merging that PR publishes the result. It publishes scenario terminal recordings next to this page, because GitHub artifact links require authentication and eventually expire. It never downloads the encrypted private findings artifact.

The importer identifies a workflow by its file path. A candidate tag in the displayed run title does not change the report identity or prevent publication. A public report artifact must have been created during the current attempt; a partial report left by an earlier cancelled attempt cannot supply a new verdict. After rerunning failed scenario jobs, check that the dependent report job also completed and wrote a fresh artifact. GitHub regenerated it automatically in the full rerun above; if no fresh report exists, rerun that job before importing.

To import one completed run manually, dispatch `import-fault-security.yaml` in `HeimdallOS/heimdallos.github.io` with its numeric `run_id`. A missing or expired public artifact is stated in the report. Advisory review jobs do not count as completed agent reviews: their PR comments say whether the provider ran or was skipped.

## Frequently asked questions

### Does a green workflow mean the release passed every check?

No. Check the suites in the report. Skipped and not-run suites provide no evidence of a pass. A report-generation job can succeed even when a scenario in the same workflow fails.

### Does the security stand publish working attacks?

No. Public summaries omit undisclosed vulnerability details. Maintainers receive encrypted results and disclose confirmed findings with the release that fixes them.

### Can a scenario be quarantined?

Only with a tracking issue and evidence explaining the failure. Quarantine does not turn a failed scenario into a passing one.

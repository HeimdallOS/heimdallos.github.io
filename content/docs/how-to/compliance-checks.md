---
title: Run and interpret compliance checks
description: Run Kubernetes behavior, Pod Security admission and configuration checks against a published HeimdallOS image.
weight: 34
section: security
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

The `compliance` workflow boots a disposable HeimdallOS cluster and preserves the evidence from Kubernetes conformance, Pod Security admission, kube-bench and Kubescape. Use its [report](/reports/compliance-latest/) to distinguish passing tests, benchmark findings and checks that did not run. The [compliance mapping](/docs/reference/compliance-mapping/) explains the limits of this evidence.

The live checks described here run from `ci/compliance` in [implementation PR #103](https://github.com/HeimdallOS/heimdall/pull/103). The [release gate in PR #118](https://github.com/HeimdallOS/heimdall/pull/118) is not merged yet. Until those changes reach the default branch, use the explicit branch in the command below; release publication is not yet protected by this gate.

## Prerequisites

You need a published installer and imager for the same release, permission to dispatch workflows in `HeimdallOS/heimdall`, and an available runner with the `self-hosted`, `heimdall` and `kvm` labels. The workflow builds the matching CLI and CNI bundle on that runner. It requires at least 25 GiB of free space before creating sparse VM disks.

The checks use no AI agent and need no agent token. Keep release jobs ahead of diagnostic runs; cancel your queued diagnostic job if a release is waiting.

## Start a run

Select the **compliance** workflow in GitHub Actions and use **Run workflow**. Set `version` to the published release, `backend` to `hydrophone`, and `mode` to `full`. A source commit can be supplied when the image has no corresponding tag or revision label; the workflow refuses to guess it.

The live full run used this command on the implementation branch:

```sh
gh workflow run heimdall-compliance.yaml -R HeimdallOS/heimdall \
  --ref ci/compliance -f version=v1.15.0-heimdall.1 \
  -f backend=hydrophone -f mode=full
```

Use the merged default branch for subsequent runs. Sonobuoy is an explicit fallback when the Hydrophone harness cannot run. A failing test does not automatically trigger a fallback. `mode=quick` selects Sonobuoy's short harness check; it cannot satisfy the release gate.

The full run [49061101194](https://github.com/HeimdallOS/heimdall/actions/runs/49061101194) booted three control planes and two workers from v1.15.0-heimdall.1, with Kubernetes v1.38.0-rc.1. The test process reported:

```text
Will run 467 of 3303 specs
```

The completed [report](/reports/compliance-49061101194/) records 467 passed, zero failed and zero skipped among the selected conformance tests. The 2836 skipped specs in the raw log are outside that selection. The full suite took 1 hour 59 minutes.

## Verify the result

Open the run's summary and the corresponding entry under [Test reports](/reports/). Check the image digest, source commit, Kubernetes version and cluster size before comparing results.

The conformance artifact preserves `e2e.log` and JUnit. The report importer copies those files beneath `/reports/evidence/<run-id>/` and links them from the report. Raw benchmark JSON and terminal recordings remain in the `compliance-results` workflow artifact. Artifact retention is 90 days; a report with an unavailable artifact says so rather than inventing counts.

The proposed release gate calls the full workflow before GitHub release publication. Once that gate is merged, the release includes `heimdallos-conformance-<version>.tar.gz` and its verification bundle. The archive is also listed in the signed SHA-256 and SHA-512 checksum files. Its notes link the reports index and source run while the report PR is being published.

Pod Security probes check four cases: an ordinary baseline pod is accepted with a restricted warning, a privileged pod is refused by the default baseline policy, a privileged pod is refused in an explicitly restricted namespace, and a restricted-compliant pod is accepted there. They use server-side dry runs and delete their temporary namespace.

The same run passed all four probes:

```text
PASS: default accepts baseline and warns restricted
PASS: default refuses privileged
PASS: restricted refuses privileged
PASS: restricted accepts compliant pod
```

![Live Pod Security admission probes](pss.gif)

Download the [admission recording](pss.cast). The raw results include the API server’s baseline and restricted refusal messages.

CIS and Kubescape findings stay visible even when the collection job succeeds. A green job requires passing conformance and PSS checks and usable scanner evidence; it does not mean every benchmark control passed.

## Inspect a CIS applicability finding

In the diagnostic run [49058742387](https://github.com/HeimdallOS/heimdall/actions/runs/49058742387), kube-bench recorded 56 passes, 21 failures and 54 warnings on the sampled control plane, and 18 passes, one failure and six warnings on the sampled worker. This run did not establish a conformance or PSS result: failures in those steps were masked by the old shell pipeline. The workflow now rejects missing evidence.

CIS check 4.1.1 looked for `/etc/systemd/system/kubelet.service.d/10-kubeadm.conf`. A subsequent live inspection found no such file on the control planes or sampled worker, while the HeimdallOS service list showed kubelet running. The versioned exceptions file annotates this different service layout and retains the raw failure. Effective configuration and equivalent controls still need review.

![Live control-plane service and file inspection](cis-layout.gif)

![Live worker service and file inspection](cis-layout-worker.gif)

Download the [control-plane recording](cis-layout.cast) and [worker recording](cis-layout-worker.cast). These are read-only inspections of the disposable test cluster.

## Reusable workflow diagnostic

The [integration report](/reports/compliance-49072078589/) records a separate quick run through the reusable release-workflow call. Release building and publication were disabled. The run passed the single selected e2e test and all four PSS probes, then scanned NSA, MITRE and CIS together in one Kubescape invocation. Its JSON retains separate framework results and the DISA STIG/FIPS gaps.

Sonobuoy reported eight passed cases: one e2e test and seven suite lifecycle hooks. Reports retain those counts with the unit `reported cases`; they are not eight conformance tests. This quick run does not replace the full result above. When a reusable call has a skipped sibling job, imported suites link to the executed job. Ambiguous job matches link to the whole run.

## Schedule and publication

The workflow configures full checks weekly on the latest published edge image, Sunday at 01:00 UTC; the release gate adds full checks to the release dependency graph. These automatic triggers take effect after the implementation PRs merge. Manual dispatch is also available. While scheduled triggers are unreliable, maintainers must dispatch and inspect the runs explicitly.

The site's importer polls hourly. It opens one report PR per completed release run and batches standalone runs into one PR per UTC week. Site CI validates the report before it is merged. This polling uses the site's token and does not require a cross-repository secret. The stable latest-report link selects the newest source run, even if older evidence was imported later.

## Undo and cleanup

The workflow destroys its QEMU cluster and local registry in its cleanup steps, including after failed checks. Cancelling a queued run creates no cluster. After cancelling an active run, inspect the cleanup steps and retained cluster logs before reusing that runner. Delete only resources belonging to that run.

## Troubleshooting

- **No source commit found:** provide the image's build commit; do not substitute the current branch head.
- **Not enough disk space:** release runner hygiene or the owner must recover space. Do not delete another job's cache or VM.
- **Missing summary or JUnit:** treat the run as unverified or failed. A green job without evidence is not a successful test.
- **CIS file-path failure:** compare the effective node layout with the check. Annotate verified differences in `tests/compliance/cis-exceptions.yaml`; do not rewrite raw counts.
- **Skipped Kubescape controls:** inspect whether they need manual review, host sensor data or resources absent from this cluster.

## Frequently asked questions

### Does this run DISA STIG or verify FIPS mode?

No. DISA STIG is not covered because no reviewed policy source is available and the inspected Kubescape catalogue provides none. CIS results do not substitute for DISA STIG. FIPS userspace builds and per-service boot checks remain in the design note. Reports mark both gaps as not run.

### Why can the report show failed benchmark suites after a successful workflow?

The collection gate checks that scanners produced evidence. Benchmark findings are preserved for review. Conformance or admission failures block the release gate.

---
title: Why HeimdallOS keeps features outside the base OS
description: The 48-patch audit, its measured upstream exposure, and the checks required before moving features into extensions or separate services.
weight: 35
verified:
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS puts its features in separate services, system extensions, clients and cluster add-ons wherever those interfaces can preserve behavior. Keeping the inherited OS changes small makes upstream updates easier to review. Runtime patches remain for bug fixes and requirements that external interfaces cannot meet.

The [patch audit](https://github.com/HeimdallOS/heimdall/blob/7cdfbc913/docs/process/patch-series.md) reviews 48 first-parent patches at source `8c1630f5b09e4c51e73c22f9aab28dd5993e4858`. Together they touch 692 distinct files. Each row gives a placement decision, added and deleted lines, and upstream activity; the appendix lists every touched file. These are measurements of that snapshot, not a count of the current release's patches.

## What the audit found

The hypervisor removal touches 426 files and has the greatest measured overlap with upstream changes. HeimdallOS excluded it to reduce base-node scope and avoid its new, unstable test surface; optional virtualization belongs in a separately installed extension or cluster add-on. A smaller build switch could preserve dormant upstream source, but it must still reject unsupported configuration and API requests and avoid starting hypervisor services. This switch has not been implemented or boot-tested.

The audit suggested moving the node API out of machined and next to apid. At the audited source it called machined handlers directly and read local credentials. Since v1.15.0-heimdall.5 it runs as a separate process, `nodeapi`, in its own cgroup with a memory limit, no capabilities and its own SELinux domain. It reaches the node through machined's local socket, and it reads the etcd client credentials from machined's state ([#191](https://github.com/HeimdallOS/heimdall/issues/191)). It is still part of the OS image and not a system extension.

The kubelet image recipe already runs outside node code. Moving it to image-builder would reduce repository wiring, while keeping upstream Kubernetes binaries. Discovery and branding follow-ups must wait for the release owners' changes. Apart from the node API process, the audit describes these moves; it does not claim they have shipped.

This source audit has no release verification badge: it did not run a release on a cluster.

## What was checked

On 13 December, the audit's 48 file and line totals were checked against Git in development pod `dev`; their union contained 692 paths. The complete series merged textually with upstream main `322dbaec6899773660400d44b533c0038314f0f7` in a `git merge-tree` probe. That probe returned tree `12c62f33b57c43f0daaec74a4c07dd8d29a87876` with exit status 0. The [terminal recording](/docs/project/patch-series/audit.cast) also records the documentation commit and passing lint and license checks.

![Recorded merge probe and documentation checks](/docs/project/patch-series/audit.gif)

A separate pod check applied all 48 deltas in order with `git apply --3way --cached` in an isolated index. Each application exited 0 and the final tree matched the merge probe. These textual checks do not prove compilation or boot. The audit measures upstream path activity from 13 September through the recorded upstream revision as a prioritization aid. It does not call those edits conflicts. See the [imported audit checks](/reports/w3-slim-audit-2026-12-13/) for CI evidence; OS suites that did not run remain marked as not run.

## Restoring upstream files without changing their license

[PR #128](https://github.com/HeimdallOS/heimdall/pull/128) replaces the added-file blocker with a provenance check. A restored file must be byte-identical to a regular file in the pinned upstream fork point or an ancestor. The checker prints the matching commit and preserves the original header. Every other new source file still needs Apache-2.0; an unrelated MPL notice does not grant an exception.

The live probe in `dev2` restored `internal/pkg/libvirt/client.go`, which carries MPL, and `api/machine/hypervisor.proto`, which has no per-file header upstream. Both matched commit `60990b12d8c5914b9ae0cdfd45632d81d3342342` and passed without changing their bytes. The earlier audit described the proto as carrying an MPL notice; that description was incorrect. Its provenance comes from the upstream object, not a notice in that file.

The initial fourteen regression tests passed. They cover older upstream versions, renamed paths, unrelated and modified MPL additions, missing history, mixed notices, new headerless code, symlinks, mutable refs and Git replacement objects. The [terminal recording](/docs/project/patch-series/licenses.cast) shows the tests and the two real restorations. The [CI report](/reports/w3-slim-license-provenance/) records the automated check; it does not claim a node build or a hypervisor extraction.

![License provenance checks and upstream restoration](/docs/project/patch-series/licenses.gif)

A follow-up review added three cases, bringing the suite to **17 passing tests**: a file introduced only by an upstream merge commit, a changed MPL copy that Git recognizes by similarity, and an exact upstream copy. Merge-only history is searched; copy similarity alone never grants a new file an exception. The updated checker also passed against the dormant-source candidate and printed upstream provenance for 227 source paths. This remains a source check, not evidence that a node boots.

The [follow-up recording](/docs/project/patch-series/licenses-17.cast) shows the 17 tests and the candidate check. The [CI report](/reports/w3-slim-license-provenance/) now points to the updated automated run.

![Merge and copy provenance regression checks](/docs/project/patch-series/licenses-17.gif)

## Frequently asked questions

### Does this change an existing cluster?

No. The audit changes documentation. Each implementation needs its own tests and recorded live run before release.

### Will moving files reduce the historical patch count?

Appending another commit does not remove earlier commits. The series report must compare a normalized active series or the remaining inherited-file delta at the same base and target. A lower historical patch count is not claimed here.

### What stays compatible?

The node API and machine configuration formats remain compatible. Machine-readable identifiers stay intact; user-facing names use HeimdallOS. Moving a service must preserve its authorization and failure behavior as well as successful requests.

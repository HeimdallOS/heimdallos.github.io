---
title: Differences from Talos Linux
description: Where HeimdallOS follows Talos Linux and where the fork maintains its own behavior.
weight: 20
verified: v1.15.0-heimdall.1-103-g177ad8654, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS keeps the Talos API and machine configuration contract while maintaining its own project governance, release infrastructure, and OS identity. The [roadmap](https://github.com/HeimdallOS/heimdall/blob/main/ROADMAP.md) explains the fork's changes and planned replacements.

HeimdallOS follows upstream release tags with its own patch series, open services and public checks. The upstream kernel, package base, default kubelet image and talosctl remain in use. See [upstream sync](/docs/project/upstream-sync/).

## Compatibility checked on 13 December 2026

The [command matrix](/docs/how-to/move-from-talos/#client-compatibility-limits)
records results for the published HeimdallOS `v1.15.0-heimdall.1` release.
The [configuration report](/reports/2026-12-13-config-corpus/) and
[ecosystem report](/reports/2026-12-13-ecosystem/) provide the live evidence.

| Interface or tool | Verified behavior | Limit |
| --- | --- | --- |
| Upstream client 1.15.0-rc.0 | Configuration, bootstrap, health, snapshot, logs, Kubernetes upgrade and OS reinstall | OS reinstall uses the same release; it does not test a version transition |
| Upstream client 1.14.8 | Configuration, bootstrap, health, snapshot, logs and OS reinstall | `upgrade-k8s` refuses a 1.15 server; [issue #123](https://github.com/HeimdallOS/heimdall/issues/123) |
| HeimdallOS client against upstream 1.15.0-rc.0 | All thirteen command checks, including safe reset preview and Kubernetes upgrade | OS upgrade reinstalls the pinned upstream release |
| Upstream `reset` | Neither tested client exposes `--dry-run` | The check never substitutes a destructive reset |
| Machine configuration | All ten fixtures validate and a booted node accepts them | Acceptance does not establish network failover, encryption or extension operation |
| Terraform provider | Generates and applies configuration, bootstraps the cluster and checks health | The VM is provisioned separately |
| talhelper and talm | Generate configuration and apply it to a booted node | talhelper uses its supported 1.14.8 generation contract and emits a version warning |
| Cluster API Talos providers | Controllers generate configuration that a booted node accepts | Configuration generation/apply fallback; no infrastructure lifecycle claim |

The migration guide links the terminal recordings and lists the pinned tool
versions. Client generation uses the legacy 1.13 configuration contract;
ecosystem tools generate their own document formats. Omni is outside this matrix.

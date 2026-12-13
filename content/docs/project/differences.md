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

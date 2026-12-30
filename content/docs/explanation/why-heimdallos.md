---
title: Why HeimdallOS
description: What HeimdallOS changes for people who run Talos Linux today, which parts already work and which are still being built.
weight: 10
---
HeimdallOS runs the same nodes as Talos Linux: the same immutable system without a shell, the same API, and the same machine configuration. If you run Talos, your `talosctl`, your configuration files and your automation keep working. What changes is who decides where the system goes, and a set of changes that make a cluster depend less on outside services and make mistakes harder to make.

This page lists those changes one by one. Some of them already work, and the others are being built in public. Each item says which is which and links to the issue or pull request where you can follow the work.

## An upstream release with a patch series

A HeimdallOS release is an upstream Talos release tag with a small patch series applied on top. Starting with [v1.15.0-heimdall.4](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.4), the series is merged onto the stable Talos v1.15.0 tag; the earlier releases were built on an untagged commit of upstream main, recorded in the [upstream-sync report](/docs/project/upstream-sync/). Every release also ships the series as a patch archive for those who build their own Talos with some or all of these changes. It keeps the upstream kernel, the `siderolabs/pkgs` package base, the default `ghcr.io/siderolabs/kubelet` image and compatible machine configuration and APIs. The command name `talosctl` stays. The plan is to turn it into a thin alias over the kubectl node API, which already handles the common node operations, as the [kubectl section](#kubectl-instead-of-talosctl) below describes. HeimdallOS adds open replacements for closed services, fixes that upstream does not take, and public checks and reports. Its build and signing pipeline publishes the resulting images.

[Names and defaults](/docs/explanation/names-and-defaults/) explains why the operating system presents itself as HeimdallOS while API identifiers and upstream defaults stay compatible. A separate package-base effort is parked as a fallback if the upstream licence changes; it is not the package base of this release.

## Nobody can close the license

Talos Linux is licensed under MPL-2.0, and HeimdallOS keeps that license for the code it inherited. New code in HeimdallOS is licensed under Apache-2.0, and the project never asks contributors for a Contributor License Agreement or a copyright assignment. Every author keeps the copyright in their own code. To move HeimdallOS to a closed or source-available license, the project would need the consent of every one of them, so no company or maintainer can do it alone.

The [licensing guide](https://github.com/HeimdallOS/heimdall/blob/main/LICENSING.md) describes how inherited files move to Apache-2.0, either with the consent of their authors or by being rewritten from scratch. A CI check runs on every pull request and rejects a change that drops a license notice or a sign-off.

## The community decides, not one vendor

Sidero Labs develops Talos and decides its roadmap. In September 2026 Sidero Labs [joined Yardi](https://www.siderolabs.com/blog/sidero-labs-joins-yardi), and it has said that Talos stays open source under MPL-2.0.

Under its governance rules, HeimdallOS is run by maintainers from more than one company, and maintainers who work for the same employer hold at most a third of the votes. Decisions are made in public issues and at a weekly community meeting that anyone can join. The [governance document](https://github.com/HeimdallOS/heimdall/blob/main/GOVERNANCE.md) sets out the rules, and the [roadmap](https://github.com/HeimdallOS/heimdall/blob/main/ROADMAP.md) shows what is planned and in what order.

## Test results are public

HeimdallOS publishes the results of its test pipelines on the [test reports](/reports/) page, grouped by version, with links to the CI logs and to recordings of the cluster tests. A suite that did not run is listed as not run, so you can see what was checked for the version you are about to install and what was not.

The test pipeline is still growing: the reports show the unit tests and the security scans, and every release is booted in a QEMU cluster before it is published, as the next section describes. Kubernetes conformance and the upgrade and rollback tests are added as they start running on the project's own CI runners.

## Releases are built, tested and signed in the open

A HeimdallOS release is built by a public GitHub Actions workflow on the project's own CI runners, from a git tag, and never on a maintainer's laptop. The workflow uses the upstream kernel and package base to build the boot images and installer, boots them in a QEMU cluster of a control plane node and a worker, and runs the short integration tests on that cluster. If a test fails, nothing is published.

When the tests pass, the workflow pushes the images to `ghcr.io/heimdallos`, signs them with Sigstore keyless signing, attaches an SPDX software bill of materials to the installer image as a signed attestation, and publishes the boot images, the checksums and their signatures as a GitHub release. The signature names the workflow that made the release, so you can check with `cosign verify` that an image came from that workflow and was not built somewhere else. The release notes list the exact commands.

The workflow was added in [pull request #35](https://github.com/HeimdallOS/heimdall/pull/35) and has published every release since v1.15.0-heimdall.1; the requirements it meets are described in [issue #24](https://github.com/HeimdallOS/heimdall/issues/24). Since v1.15.0-heimdall.4, the release notes name the Talos release the build is on, link its release notes and list only the HeimdallOS changes.

## Discovery without an outside server

Nodes of a cluster use a discovery service to find each other, to show the cluster members in `talosctl get members`, and to set up KubeSpan, the encrypted mesh between nodes. A new Talos cluster sends this traffic to `discovery.talos.dev`, a service that Sidero Labs hosts. The cluster then depends on a service on the internet: discovery does not work in a network without internet access, and the outside service learns the cluster ID and the public addresses of the nodes. The server code of that service is published under the Business Source License, which is not an open source license.

HeimdallOS has its own server for the same protocol, [HeimdallOS/discovery-service](https://github.com/HeimdallOS/discovery-service), under Apache-2.0. Since v1.15.0-heimdall.2, every HeimdallOS control plane node runs this server itself, as the `discoveryd` system service, and the `talosctl gen config` of HeimdallOS points new clusters at it by default. Each node then registers with every control plane node, so the member list survives the loss of one of them, and the service accepts only the ID of its own cluster. For clusters that still run Talos, the [in-cluster recipe](https://github.com/HeimdallOS/discovery-service/blob/main/docs/talos-in-cluster.md) runs the server as a static pod on every control plane node and points every node at all of them, so the cluster needs no outside service to list its members or to build the KubeSpan mesh. The recipe works on Talos v1.14 and on HeimdallOS, and the [migration guide](/docs/how-to/move-from-talos/) shows it on a cluster that has just moved from Talos, in an order of steps that keeps the KubeSpan mesh up during the switch.

A HeimdallOS node no longer falls back to `discovery.talos.dev`. A configuration that enables the discovery service registry without naming an endpoint leaves the registry off, and a configuration that names an endpoint, including `discovery.talos.dev`, keeps working as before. The same change points the links in warnings, error messages and the software bill of materials at HeimdallOS instead of Sidero's sites; it was merged in [pull request #28](https://github.com/HeimdallOS/heimdall/pull/28).

The `talosctl` of Talos Linux, which the release notes recommend, still writes `discovery.talos.dev` into every configuration it generates. To keep a new cluster from contacting the hosted service, delete that document with a configuration patch, as the [first cluster tutorial](/docs/tutorials/first-cluster/) does. [Issue #53](https://github.com/HeimdallOS/heimdall/issues/53) tracks a default that needs no patch.

!!! note "Where to get it"
    The service was merged in [pull request #55](https://github.com/HeimdallOS/heimdall/pull/55), following its design, [docs/design/0002-in-cluster-discovery.md](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0002-in-cluster-discovery.md), and shipped in [v1.15.0-heimdall.2](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.2). Its end-to-end test starts three control plane nodes and a worker with KubeSpan while the hosted service is blocked, restarts and reboots control plane nodes, and checks from a DNS capture that no node looked up `discovery.talos.dev`. Configurations that name an endpoint keep it.

## A reset that asks before it wipes

`talosctl reset` wipes a node as soon as you press Enter. It does not show what it is about to destroy and does not ask for confirmation, so a typo such as `reset` instead of `reboot` costs you the node. It also does not warn you when a reset of control plane nodes would leave etcd without quorum, for example when you reset two of three control plane nodes at once. The `talosctl wipe` commands behave the same way.

In HeimdallOS, `talosctl reset` and `talosctl wipe` read the target nodes first, print what will be wiped and what happens to etcd, and ask you to type the node name. A reset that would break etcd quorum is refused unless you pass an explicit override flag, scripts have to pass `--yes`, and `--dry-run` prints the plan without changing anything. The node API stays the same, so other clients keep working.

!!! note "Where to get it"
    The change was merged in [pull request #26](https://github.com/HeimdallOS/heimdall/pull/26), and the problem it solves is described in [issue #17](https://github.com/HeimdallOS/heimdall/issues/17). The checks run in `talosctl`, not on the node. Download `talosctl` from the files of a HeimdallOS release, starting with [v1.15.0-heimdall.2](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.2).

## Reboots that cannot hang

Before a node reboots, shuts down or upgrades, it stops its pods and services and unmounts its volumes. If an NFS server or a Ceph cluster behind a pod volume does not answer, or if the Kubernetes API is unreachable during the drain, the node can wait forever with its services already stopped. Talos v1.14.8 limits the unmount of pod volumes, but in Talos v1.15.0-rc.0 and HeimdallOS v1.15.0-heimdall.2 the node hangs earlier: in our test with an unreachable NFS server it waited in the phase that stops system services, after `Sending SIGKILL to sandboxd`, until the server came back. The only way out is `talosctl reboot --mode force`, which also skips the steps that would have worked.

HeimdallOS puts a deadline on the whole shutdown sequence, ten minutes by default and configurable in the machine configuration. Draining the node and leaving etcd get their own shorter limits, a pod volume that does not unmount is forced and then detached, and when the deadline passes the node logs the step it was stuck in and reboots. [Limit how long a reboot can take](/docs/how-to/bound-shutdown-time/) shows the setting and the test runs.

!!! note "Where to get it"
    The change was merged in [pull request #31](https://github.com/HeimdallOS/heimdall/pull/31), which adds a `ShutdownConfig` document for the deadline, and shipped in [v1.15.0-heimdall.3](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.3). The problem is described in [issue #21](https://github.com/HeimdallOS/heimdall/issues/21).

## No hypervisor code in the base system

Talos v1.15 adds a hypervisor that runs virtual machines on a node through libvirt and QEMU, configured through the `VirtualMachineConfig`, `VirtualMachineProfileConfig`, `ContentLibraryConfig` and `StoragePoolConfig` documents. QEMU and libvirt themselves ship as separate system extensions, but the code that manages them is part of the base system: its controllers, API services and configuration documents run in `machined` on every node. The install, reboot, reset, shutdown and upgrade sequences also gained a step that stops virtual machines, which every node runs and which completes at once on a node without virtual machines. The feature was also less than a month old when HeimdallOS forked, and its tests were not stable.

HeimdallOS removed it in [pull request #29](https://github.com/HeimdallOS/heimdall/pull/29), as the maintainers decided in [section 9 of the roadmap](https://github.com/HeimdallOS/heimdall/blob/main/ROADMAP.md#9-virtual-machines-as-an-optional-extension). To run virtual machines on HeimdallOS, run them in Kubernetes with KubeVirt, as Cozystack does; the maintainers plan to bring node-level virtualization back as an optional system extension, installed only on the nodes that need it. Talos v1.14, which HeimdallOS is compatible with, never had this feature, so no configuration written for it breaks. A configuration that contains one of the removed documents is rejected with an error that names the document, so the node does not accept it and then ignore it. The change shipped in [v1.15.0-heimdall.1](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.1), the first release.

## kubectl instead of talosctl

Today you manage the nodes with `talosctl`, which has its own configuration file, its own certificates and its own permission model, while you manage everything else in the cluster with `kubectl`. HeimdallOS serves the node API as Kubernetes resources through the Kubernetes API Aggregation Layer, in the API group `node.heimdallos.dev`. With the `kubectl` and kubeconfig you already have, `kubectl get nodeinfos` shows the state of every node, and creating a `Reboot`, a `Reset` or an `Upgrade` object reboots, resets or upgrades a node. A reset and an upgrade of a control plane node are refused when they would leave etcd without quorum, and an upgrade is refused when the registry does not have the installer image. Node operations follow Kubernetes RBAC and appear in the Kubernetes audit log. [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows every operation with the output of a recorded test run. Changing the machine configuration and the remaining `talosctl` commands still go through `talosctl`, which keeps working unchanged.

!!! note "Where to get it"
    Reading node state and service logs, reboot and reset shipped in [v1.15.0-heimdall.2](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.2) ([pull request #48](https://github.com/HeimdallOS/heimdall/pull/48)), and the upgrade in [v1.15.0-heimdall.4](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.4) ([pull request #196](https://github.com/HeimdallOS/heimdall/pull/196)). The design is [docs/design/0001-kubectl-node-api.md](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0001-kubectl-node-api.md); the rest of the work, including the `talosctl` alias, is tracked in [issue #15](https://github.com/HeimdallOS/heimdall/issues/15).

## What stays the same

HeimdallOS keeps the Talos API and the machine configuration format compatible. You can move a cluster from Talos to HeimdallOS node by node and move it back the same way; the [migration guide](/docs/how-to/move-from-talos/) describes the steps. If something that works on Talos does not work on HeimdallOS, it is a bug, and the project wants to hear about it in the [issue tracker](https://github.com/HeimdallOS/heimdall/issues).


The [client matrix](/docs/how-to/move-from-talos/#client-compatibility-limits)
checks both client directions and records the previous-minor Kubernetes upgrade
restriction. The [differences table](/docs/project/differences/#compatibility-checked-on-13-december-2026)
separates successful commands from unsupported operations.

### How configuration compatibility is checked

The [machine configuration corpus](/docs/how-to/move-from-talos/#machine-configuration-compatibility-checks)
checks ten synthetic configuration shapes with a built client and a separate
booted QEMU node for each fixture. All ten passed against
`v1.15.0-heimdall.1` on 13 December 2026; the
[report](/reports/2026-12-13-config-corpus/) includes the run and recording.

| Check | What the recorded result establishes |
| --- | --- |
| VIP, bonds, VLANs and KubeSpan | Configuration validation and API acceptance |
| Custom CNI, disk encryption and extension service settings | Configuration validation and API acceptance |
| JSON6902, strategic merge and multiple documents | Patch handling, validation and API acceptance |

A relevant PR runs this check after its unit suite succeeds, and maintainers can
repeat it with `workflow_dispatch`. The check fails on a rejected configuration.
It does not establish that each configured feature operates correctly.

Separate [ecosystem checks](/docs/how-to/move-from-talos/#ecosystem-tools-checked-on-the-published-release)
on the same release passed Terraform generation, apply, bootstrap and health;
talhelper generation and apply; and talm template and apply. The Cluster API
bootstrap and control-plane providers generated a configuration accepted by a
node, using an externally provisioned VM. The
[ecosystem report](/reports/2026-12-13-ecosystem/) records the pinned versions,
talhelper's version warning and the limits of that CAPI fallback.

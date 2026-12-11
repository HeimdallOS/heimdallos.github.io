---
title: Why HeimdallOS
description: What HeimdallOS changes for people who run Talos Linux today, which parts already work and which are still being built.
weight: 10
---
HeimdallOS runs the same nodes as Talos Linux: the same immutable system without a shell, the same API, and the same machine configuration. If you run Talos, your `talosctl`, your configuration files and your automation keep working. What changes is who decides where the system goes, and a set of changes that make a cluster depend less on outside services and make mistakes harder to make.

This page lists those changes one by one. Some of them already work, and the others are being built in public. Each item says which is which and links to the issue or pull request where you can follow the work.

## Nobody can close the license

Talos Linux is licensed under MPL-2.0, and HeimdallOS keeps that license for the code it inherited. New code in HeimdallOS is licensed under Apache-2.0, and the project never asks contributors for a Contributor License Agreement or a copyright assignment. Every author keeps the copyright in their own code. To move HeimdallOS to a closed or source-available license, the project would need the consent of every one of them, so no company or maintainer can do it alone.

The [licensing guide](https://github.com/HeimdallOS/heimdall/blob/main/LICENSING.md) describes how inherited files move to Apache-2.0, either with the consent of their authors or by being rewritten from scratch. A CI check runs on every pull request and rejects a change that drops a license notice or a sign-off.

## The community decides, not one vendor

Sidero Labs develops Talos and decides its roadmap. In September 2026 Sidero Labs [joined Yardi](https://www.siderolabs.com/blog/sidero-labs-joins-yardi), and it has said that Talos stays open source under MPL-2.0.

Under its governance rules, HeimdallOS is run by maintainers from more than one company, and maintainers who work for the same employer hold at most a third of the votes. Decisions are made in public issues and at a weekly community meeting that anyone can join. The [governance document](https://github.com/HeimdallOS/heimdall/blob/main/GOVERNANCE.md) sets out the rules, and the [roadmap](https://github.com/HeimdallOS/heimdall/blob/main/ROADMAP.md) shows what is planned and in what order.

## Test results are public

HeimdallOS publishes the results of its test pipelines on the [test reports](/reports/) page, grouped by version, with links to the CI logs and to recordings of the cluster tests. A suite that did not run is listed as not run, so you can see what was checked for the version you are about to install and what was not.

The pipeline is still growing. Today the reports show the unit tests and the security scans; the QEMU cluster tests, Kubernetes conformance, and upgrade and rollback tests are added as they start running on the project's own CI runners.

## Discovery without an outside server

Nodes of a cluster use a discovery service to find each other, to show the cluster members in `talosctl get members`, and to set up KubeSpan, the encrypted mesh between nodes. A new Talos cluster sends this traffic to `discovery.talos.dev`, a service that Sidero Labs hosts. The cluster then depends on a service on the internet: discovery does not work in a network without internet access, and the outside service learns the cluster ID and the public addresses of the nodes. The server code of that service is published under the Business Source License, which is not an open source license.

HeimdallOS has its own server for the same protocol, [HeimdallOS/discovery-service](https://github.com/HeimdallOS/discovery-service), under Apache-2.0. You can run it today and point the nodes of a Talos or HeimdallOS cluster at it with the [`DiscoveryServiceConfig`](/docs/reference/configuration/cluster/discoveryserviceconfig/) document.

!!! note "In progress"
    [Pull request #28](https://github.com/HeimdallOS/heimdall/pull/28) removes `discovery.talos.dev` as the default endpoint, so that a new cluster contacts no outside service unless you configure one. Running the discovery service inside the cluster by default, on the control plane nodes and with a certificate from the cluster CA, so that a new cluster finds its members without any outside server, is tracked in [issue #19](https://github.com/HeimdallOS/heimdall/issues/19).

## A reset that asks before it wipes

`talosctl reset` wipes a node as soon as you press Enter. It does not show what it is about to destroy and does not ask for confirmation, so a typo such as `reset` instead of `reboot` costs you the node. It also does not warn you when a reset of control plane nodes would leave etcd without quorum, for example when you reset two of three control plane nodes at once. The `talosctl wipe` commands behave the same way.

In HeimdallOS, `talosctl reset` and `talosctl wipe` read the target nodes first, print what will be wiped and what happens to etcd, and ask you to type the node name. A reset that would break etcd quorum is refused unless you pass an explicit override flag, scripts have to pass `--yes`, and `--dry-run` prints the plan without changing anything. The node API stays the same, so other clients keep working.

!!! note "Merged, not released yet"
    The change was merged into the main branch in [pull request #26](https://github.com/HeimdallOS/heimdall/pull/26) and ships with the first release. The problem it solves is described in [issue #17](https://github.com/HeimdallOS/heimdall/issues/17).

## Reboots that cannot hang

Before a node reboots, shuts down or upgrades, it stops its pods and services and unmounts its volumes. Only stopping the pods has a time limit. If an NFS server or a Ceph cluster behind a pod volume does not answer, or if the Kubernetes API is unreachable during the drain, the node can wait forever with its services already stopped. The only way out today is `talosctl reboot --mode force`, which also skips the steps that would have worked.

HeimdallOS is adding a deadline to the whole shutdown sequence, ten minutes by default and configurable in the machine configuration. Draining the node and leaving etcd get their own shorter limits, a pod volume that does not unmount is forced and then detached, and every skipped step is logged. `talosctl reboot --wait` and `talosctl events` will show which step the node is waiting for.

!!! note "In progress"
    The change is in review in [pull request #31](https://github.com/HeimdallOS/heimdall/pull/31), which adds a `ShutdownConfig` document for the deadline. The problem is described in [issue #21](https://github.com/HeimdallOS/heimdall/issues/21).

## kubectl instead of talosctl

Today you manage the nodes with `talosctl`, which has its own configuration file, its own certificates and its own permission model, while you manage everything else in the cluster with `kubectl`. HeimdallOS plans to serve the node API as Kubernetes resources through the Kubernetes API Aggregation Layer, so that plain `kubectl` and every tool built on the Kubernetes API can read node state, change the machine configuration, upgrade, reboot and reset nodes. Node operations then follow Kubernetes RBAC and appear in the Kubernetes audit log. `talosctl` keeps working for compatibility.

!!! note "In progress"
    The design is [docs/design/0001-kubectl-node-api.md](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0001-kubectl-node-api.md), with status "proposed". The work is tracked in [issue #15](https://github.com/HeimdallOS/heimdall/issues/15).

## What stays the same

HeimdallOS keeps the Talos API and the machine configuration format compatible. You can move a cluster from Talos to HeimdallOS node by node and move it back the same way; the [migration guide](/docs/how-to/move-from-talos/) describes the steps. If something that works on Talos does not work on HeimdallOS, it is a bug, and the project wants to hear about it in the [issue tracker](https://github.com/HeimdallOS/heimdall/issues).

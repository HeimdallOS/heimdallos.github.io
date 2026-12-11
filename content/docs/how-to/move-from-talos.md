---
title: Move a cluster from Talos to HeimdallOS
description: Upgrade a running Talos cluster to HeimdallOS node by node, switch discovery to your own server, and go back to Talos if you need to.
weight: 10
---
!!! note "Draft"
    HeimdallOS has not published its first release yet. This guide describes the planned procedure and the commands it uses, but it shows no output, because nothing on this page has been run against a HeimdallOS release. When the first release is out, the guide will be completed from a recorded migration of a real cluster, with the output and recordings of each step. Follow the progress in the [roadmap](https://github.com/HeimdallOS/heimdall/blob/main/ROADMAP.md).

HeimdallOS keeps the Talos API and the machine configuration format, so moving a cluster is an operating system upgrade, not a reinstallation. You upgrade one node at a time to the HeimdallOS installer image, and the node keeps its machine configuration, its etcd data and its workloads.

## Before you start

You need a running Talos cluster and a `talosconfig` that can reach every node. Check that the cluster is healthy before you change anything:

```bash
talosctl --nodes <control-plane-ip> health
```

Find the Talos version that every node runs:

```bash
talosctl --nodes <ip>,<ip>,<ip> version
```

The first HeimdallOS release is planned to be compatible with Talos v1.14. If your nodes run an older version, upgrade them to Talos v1.14 first, so that the move to HeimdallOS changes only the operating system and not the version.

Take an etcd snapshot, so that you can restore the cluster if something goes wrong:

```bash
talosctl --nodes <control-plane-ip> etcd snapshot db.snapshot
```

## What stays compatible

These parts work the same on Talos and on HeimdallOS, and you do not need to change them before the move:

- the machine configuration files and patches;
- `talosctl` and the `talosconfig` file, including the client certificates;
- the node API, so tools built on it keep working.

The [test reports](/reports/) list, for each HeimdallOS version, which compatibility tests ran and what they found.

## Upgrade the nodes one by one

Upgrade the control plane nodes first, one at a time, and wait until each one is back in the cluster and etcd is healthy before you move to the next. Then upgrade the workers. The command is the usual `talosctl upgrade` with the HeimdallOS installer image:

```bash
talosctl --nodes <ip> upgrade --image <HeimdallOS installer image>
```

The image name will be published with the first release. After each node comes back, check that it runs HeimdallOS and that the cluster is healthy:

```bash
talosctl --nodes <ip> version
talosctl --nodes <control-plane-ip> health
```

## Switch discovery to your own server

A Talos cluster uses the discovery service at `discovery.talos.dev` by default. After the move, you can point the nodes at a discovery server that you run, such as [HeimdallOS/discovery-service](https://github.com/HeimdallOS/discovery-service). The endpoint is set in the machine configuration with the [`DiscoveryServiceConfig`](/docs/reference/configuration/cluster/discoveryserviceconfig/) document, and you apply it to each node as a configuration patch.

Running discovery inside the cluster by default, without a separate server, is tracked in [issue #19](https://github.com/HeimdallOS/heimdall/issues/19). This section will describe both ways once that work is released.

## Go back to Talos

Moving back is the same operation in the other direction: upgrade the nodes one by one to the Talos installer image of the version you came from.

```bash
talosctl --nodes <ip> upgrade --image factory.talos.dev/metal-installer/<schematic ID>:<version>
```

Talos v1.14 installer images come from the Image Factory. Use the same schematic ID and version that your nodes ran before the move.

If you switched discovery to your own server, you can keep it, because Talos nodes use the same protocol, or point the nodes back at `discovery.talos.dev`.

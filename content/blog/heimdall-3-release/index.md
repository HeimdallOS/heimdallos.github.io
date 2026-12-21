---
title: "HeimdallOS v1.15.0-heimdall.3: reboots that finish, VEX in every release"
description: "The third HeimdallOS release limits how long a reboot can take, checks every release for known vulnerabilities, fixes DoH connections and local QEMU clusters."
date: 2026-12-17
author: Timur Tukaev
---

We have released HeimdallOS v1.15.0-heimdall.3. Like the earlier releases, it is a prerelease, because it is built from the Talos 1.15 branch, which has no final release yet. The images are in `ghcr.io/heimdallos`, and the boot images, `talosctl`, SBOMs, checksums and signatures are on the release page: https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.3. Below are the changes that matter most to users.

## A reboot always finishes

Before a node reboots, shuts down or upgrades, it stops its pods and services and unmounts its volumes. When a pod writes to an NFS volume and the NFS server stops answering, a node on heimdall.2 never finished the reboot: in our test it was still stuck 20 minutes later, when the test gave up ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49821649761)). The new `ShutdownConfig` document limits the whole stop to a timeout, 10 minutes by default. When the timeout passes, the node logs the step it is stuck in, flushes its disks and reboots. In the same test, the node came back 10 minutes and 47 seconds after the reboot request ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49843651713)). An upgrade is limited the same way up to the moment the node writes the new version to disk, so a stuck upgrade reboots the node into the version it already runs. How to set the timeout and read the log is described in [Limit how long a reboot can take](/docs/how-to/bound-shutdown-time/).

## Every release is checked for known vulnerabilities

Before a release is published, the release workflow builds an SBOM for every image and scans it with Trivy and Grype. If either scanner finds a fixable high or critical vulnerability that we haven't assessed, the release is not published. Our assessments go out with the release as an OpenVEX file and as a signed attestation on every image, so a security team can see which reported vulnerabilities don't affect HeimdallOS and why. [How we prove what is in an image](/docs/explanation/image-evidence/) explains how to verify this.

## DoH connections close when the servers change

When a node resolves names over DNS-over-HTTPS and the configuration switches to other servers, heimdall.2 kept the connection to the old server open for 90 seconds, until the idle timeout closed it. Now the node closes it within two seconds of the switch, and no queries fail in the meantime. We checked this on a live cluster, switching between 1.1.1.1 and 8.8.8.8 three times under a load of 16 parallel query loops ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49944693405)). Jens van de Wiel ([@JensvandeWiel](https://github.com/JensvandeWiel)) contributed the fix and has also proposed it to Talos.

## Local QEMU clusters work without extra steps

`talosctl cluster create qemu` starts a local cluster of QEMU virtual machines on your workstation and downloads the CNI plugins when the host lacks them. Only `talosctl` creates clusters: `kubectl` talks to the API of a cluster that is already running. The `talosctl` that we publish with HeimdallOS releases looked for them at an address that didn't exist, so a local cluster wouldn't start. Now the release publishes the plugins for amd64 and arm64, and `talosctl` downloads them from the release it was built from. A new `--cni-bundle-url` flag lets you point it elsewhere ([run](https://github.com/HeimdallOS/heimdall/actions/runs/50087950056)). New local clusters are called `heimdallos-default` instead of `talos-default`; when you don't pass `--name`, commands such as `show` and `destroy` still find a `talos-default` cluster you created earlier and say so in a warning. Siegfried Stumpfer ([@Tech-with-Siegfried](https://github.com/Tech-with-Siegfried)) contributed this change.

## Changes to how releases are built and checked

Every release now ships `talosctl` for Linux and macOS on amd64 and arm64, and an archive of our patch series on top of the Talos tag the release is built from, so you can see exactly how the HeimdallOS code differs from Talos. Before publishing, the release workflow verifies the signatures and attestations of every candidate image and does not publish the release if any image lacks them or a signature doesn't match. The unreachable NFS test from the first section is now a required release check: the next release goes out only if the node in that test reboots within its timeout.

Since 15 December, builds and unit tests on our own CI runners had been failing now and then. The image builder lost packets during TLS handshakes with the registry, because its network had a larger MTU than the network of the runner VM, and some tests ran out of time on the slow network-replicated disk. The builder now runs in the runner's network, test temporary files live in memory, and the main branch passes the build and the tests without manual reruns. Jens van de Wiel fixed the tests that failed on a busy machine.

## How to upgrade

If your nodes already run HeimdallOS heimdall.1 or heimdall.2, a node moves to this release with `talosctl upgrade` and the installer from the release. Upgrade control plane nodes one at a time so that etcd keeps its quorum:

```console
$ talosctl -n <node> upgrade --image ghcr.io/heimdallos/installer:v1.15.0-heimdall.3
```

`kubectl` is the main way to work with HeimdallOS nodes. Every node serves the `node.heimdallos.dev` API, and the cluster's API server serves it next to its own resources through the API Aggregation Layer, so Kubernetes RBAC decides who may touch a node and the Kubernetes audit log records every request. One command shows the version and readiness of every node before and after the upgrade:

```console
$ kubectl get nodeinfos
```

Through `kubectl` you can already read node state and service logs and reboot or reset nodes; node upgrades are the next operation we are moving into this API. [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows how.

A Talos cluster moves to HeimdallOS with the same `talosctl upgrade`, one node at a time and with its workloads running: each node keeps its machine configuration, its etcd data and the volumes of its pods. What to check before the move, the order of the nodes and how to go back to Talos are described in [Move a cluster from Talos to HeimdallOS](/docs/how-to/move-from-talos/).

## Who made this release

This release contains changes from three people: Timur Tukaev ([@tym83](https://github.com/tym83)), Jens van de Wiel ([@JensvandeWiel](https://github.com/JensvandeWiel)) and Siegfried Stumpfer ([@Tech-with-Siegfried](https://github.com/Tech-with-Siegfried)). Changes are reviewed and merged by the HeimdallOS maintainers, George Gaál ([@gecube](https://github.com/gecube)) and Timur Tukaev. Thank you, Jens and Siegfried, for your fixes.

The full list of changes is on the release page. Questions and feedback are welcome in our Slack workspace at https://heimdallos.github.io/slack/, in GitHub Discussions and at the community meeting every Tuesday at 15:00 UTC: https://heimdallos.github.io/meeting/.

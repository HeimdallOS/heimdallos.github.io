---
title: "Names and defaults: what HeimdallOS changed from Talos and what it keeps"
description: Why new HeimdallOS nodes get heimdall- hostnames and run the kubelet from ghcr.io/heimdallos/kubelet, why upgraded nodes keep their old names, and which Talos names stay because the API depends on them.
weight: 30
verified: v1.15.0-e2e.109, 2026-12-12
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->
A new HeimdallOS node that generates its own hostname calls itself `heimdall-xxx-yyy`, and a new machine configuration runs the kubelet from `ghcr.io/heimdallos/kubelet`. A node that you upgrade from Talos, keeps its `talos-xxx-yyy` hostname and the kubelet image its configuration names. Names that belong to the API, such as the `*.talos.dev` resource types, `talosctl` and the configuration fields, have not changed at all.

HeimdallOS changed these names for two reasons. Talos is a trademark of Sidero Labs, so HeimdallOS does not present itself to users as Talos: not in hostnames, not in boot menus and not in its messages. And a node should not pull its software from Sidero's registry unless its configuration asks for that, which is why HeimdallOS builds its own kubelet image. Everything an existing cluster depends on stays as it was, because changing node identities during an upgrade would disrupt the cluster.

This page explains each change and shows what we saw in the end-to-end test that checks it. The fresh-install and Talos v1.14.8 migration checks passed in [run 48977757172](https://github.com/HeimdallOS/heimdall/actions/runs/48977757172) on 12 December 2026, using v1.15.0-e2e.109. The full run failed while creating the separate previous-HeimdallOS cluster; it does not establish that upgrade path.

![Generated hostnames on a fresh install](names-and-defaults/fresh-hostname.gif)

## Generated hostnames

A node needs a hostname before it joins Kubernetes, because the kubelet registers the node under that name and etcd names its member after it. When neither the machine configuration nor the DHCP server gives the node a name, and the `HostnameConfig` document sets `auto: stable` or `auto: addr`, the node makes one up. With `stable` the name comes from a hash of the node identity, a random value that the node creates on its first boot and keeps on its system disk; with `addr` it comes from the node's address.

A new HeimdallOS node starts that name with `heimdall-`. This is the worker of a cluster that the test installed from scratch, with hostnames from DHCP turned off:

```console
$ talosctl -n 172.20.1.2,172.20.1.3 get hostnamestatus
NODE         NAMESPACE   TYPE             ID         VERSION   HOSTNAME           DOMAINNAME
172.20.1.2   network     HostnameStatus   hostname   1         heimdall-s65-j30   
172.20.1.3   network     HostnameStatus   hostname   1         heimdall-00a-v99
```

Recording: [fresh-fresh-hostname.cast](names-and-defaults/fresh-fresh-hostname.cast).

A node that ran Talos keeps the `talos-` prefix after the upgrade. Renaming it would make Kubernetes see a new node, while the Node object with the old name stayed behind as `NotReady`, and a control plane node would rejoin etcd under a different member name. To avoid that, the node records the prefix in its identity when it creates the identity. An identity that Talos or an earlier HeimdallOS build wrote has no prefix in it, and the node reads that as `talos`. This is the same check on a Talos v1.14.8 cluster, before and after the upgrade to HeimdallOS:

```console
$ talosctl -n 172.20.1.2,172.20.1.3 get hostnamestatus
WARNING: 172.20.1.2: server version 1.14.8 is older than client version 1.15.0-e2e.109, 172.20.1.3: server version 1.14.8 is older than client version 1.15.0-e2e.109
NODE         NAMESPACE   TYPE             ID         VERSION   HOSTNAME        DOMAINNAME
172.20.1.2   network     HostnameStatus   hostname   1         talos-bou-cac   
172.20.1.3   network     HostnameStatus   hostname   1         talos-i74-69s
```

Recording: [talos-before-hostname.cast](names-and-defaults/talos-before-hostname.cast).

After the upgrade:

```console
$ talosctl -n 172.20.1.2,172.20.1.3 get hostnamestatus
NODE         NAMESPACE   TYPE             ID         VERSION   HOSTNAME        DOMAINNAME
172.20.1.2   network     HostnameStatus   hostname   1         talos-bou-cac   
172.20.1.3   network     HostnameStatus   hostname   1         talos-i74-69s
```

Recording: [talos-after-hostname.cast](names-and-defaults/talos-after-hostname.cast).

The node gets a new identity, and with it a `heimdall-` hostname, only when its system disk is wiped, for example by `talosctl reset`. A reset changes the generated hostname anyway, because the hash comes from the identity.

## The kubelet image

The kubelet is the only Kubernetes component that HeimdallOS runs as a system service, from a container image named in the machine configuration. Talos uses `ghcr.io/siderolabs/kubelet`. HeimdallOS now builds `ghcr.io/heimdallos/kubelet` from the kubelet binaries that the Kubernetes project publishes: the build checks the checksum of each binary and the signature that the Kubernetes release process attached to it, and puts it into the same Debian base image with the same tools, so either image works on any node. The image is built for amd64 and arm64, for every patch release of the Kubernetes versions that HeimdallOS supports, and is signed in the GitHub workflow that builds it.
Each version has two variants, as Sidero's image has. The tag `v1.38.0-rc.1` (also `v1.38.0-rc.1-slim`) holds the tools that most clusters need for volumes and networking. The tag `v1.38.0-rc.1-fat` adds clients for Ceph, CIFS, GlusterFS and iSCSI.

Configurations that `talosctl gen config` creates now name the HeimdallOS image, and so do the nodes of a fresh install:

The run log checked both nodes and reported:

```text
e2e-upgrade fresh: PASS: a new install generates heimdall- hostnames and runs ghcr.io/heimdallos/kubelet
```

The terminal recording of the [resource listing](names-and-defaults/fresh-fresh-kubelet.cast) shows the resource IDs; the image assertions are in the linked run log.

A configuration that names `ghcr.io/siderolabs/kubelet` keeps working, and an upgrade of the operating system does not change it. The image changes only when the configuration changes, and the usual way is `talosctl upgrade-k8s`: its `--kubelet-image` flag now defaults to `ghcr.io/heimdallos/kubelet`, and it says so when it moves a node to another repository. This is the end of the run on the cluster that came from Talos:

[Watch the Kubernetes upgrade](names-and-defaults/talos-upgrade-k8s.cast). The run log then reported:

```text
e2e-upgrade talos: PASS: upgrade-k8s moved the kubelet to ghcr.io/heimdallos/kubelet and the cluster is healthy
```

To stay on Sidero's image, pass `--kubelet-image ghcr.io/siderolabs/kubelet` to `talosctl upgrade-k8s`.

## Messages and boot menus

The node now uses its own name in what it prints. The events that a node reports to its cloud platform say `HeimdallOS is ready for user interaction.`, and the GRUB menu offers `Reset HeimdallOS installation and return to maintenance mode`. A boot menu written by Talos keeps working after the upgrade, because the node finds the reset entry by the word "Reset".

`talosctl` manages Talos nodes as well as HeimdallOS nodes, so its help and error messages name neither and speak of "the node" or "the operating system". The compatibility check of `talosctl upgrade-k8s`, for example, now prints `node version 1.15.0 is compatible with Kubernetes version 1.38.0` instead of `Talos version ...`.

## What keeps the Talos name

HeimdallOS keeps the Talos API and the machine configuration format compatible, so every name that a client, a configuration file or a running node depends on stays as it is:

- the resource types and API groups under `*.talos.dev`, such as `members.cluster.talos.dev`, and the labels and annotations `talos.dev/*`, `networking.talos.dev/*`, `cluster.talos.dev/*` and `extensions.talos.dev/*` that the node puts on Kubernetes objects;
- the "Talos API" itself and its certificate authority, which is what `talosctl rotate-ca --talos` rotates;
- `talosctl`, its flags such as `--talos-version`, the `talosconfig` file, the `~/.talos` directory and the `TALOSCONFIG` variable;
- the machine configuration fields and the kernel parameters such as `talos.config` and `talos.platform`;
- the Kubernetes objects that the node creates and finds again by name: the `talos` Service in the `default` namespace, the `talos-bootstrap-manifests-inventory` ConfigMap and the `talos` field manager of server-side apply;
- `ID_LIKE=talos` in `/etc/os-release` (its `NAME` and `ID` are HeimdallOS), and the `talos-time`, `talos-level` and `talos-service` fields of the JSON logs that a node sends, which log pipelines parse;
- the `-talos` suffix of the kernel version, which comes from the kernel package that HeimdallOS still takes from Sidero and which system extensions are built against.

A few names still show Talos and are being changed with their own upgrade tests: the file names of systemd-boot images and the UEFI boot entry on nodes that boot with UEFI ([issue #87](https://github.com/HeimdallOS/heimdall/issues/87)), the `talos-default` name of local clusters that `talosctl cluster create` makes ([issue #88](https://github.com/HeimdallOS/heimdall/issues/88)), and the flannel and debug images, the Image Factory and the discovery service that the defaults still take from Sidero ([issue #89](https://github.com/HeimdallOS/heimdall/issues/89)).

## Frequently asked questions

**Will my nodes get new hostnames when I upgrade to HeimdallOS?** No. A node keeps the hostname it has, whether it came from the configuration, from DHCP or from the node itself. Only a node installed from scratch, or one whose system disk was wiped, generates a `heimdall-` name.

**Can I keep running Sidero's kubelet image?** Yes. A node runs the image its configuration names. Keep `ghcr.io/siderolabs/kubelet` in the configuration and pass `--kubelet-image ghcr.io/siderolabs/kubelet` to `talosctl upgrade-k8s`.

**Can I move a node back to Talos?** Yes. Talos reads the identity that HeimdallOS wrote and ignores the hostname prefix in it, so a node that HeimdallOS installed would generate a `talos-` hostname again after the move. A node that you moved from Talos keeps its `talos-` name either way.

**Why does `talosctl` still have its name?** Scripts, CI pipelines and other tools call it by that name, and the maintainers decided to keep it as a compatible command.

See [Why HeimdallOS](/docs/explanation/why-heimdallos/) for the other changes in HeimdallOS.

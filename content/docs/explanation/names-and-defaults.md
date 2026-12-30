---
title: "HeimdallOS names and upstream defaults"
description: Why HeimdallOS changes the names people read while keeping Talos API identifiers, hostnames, the upstream kernel, package base, kubelet image and talosctl compatible.
weight: 30
verified: v1.15.0-e2e.136, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->
HeimdallOS identifies itself by its own name in node and installer messages, logs, boot menus and ISO labels because Talos is a Sidero Labs trademark. Identifiers that programs use remain compatible.

## Talos plus a patch series

The release model is an upstream Talos release tag plus the HeimdallOS patch series. Starting with [v1.15.0-heimdall.4](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.4), the series is merged onto the stable Talos v1.15.0 tag; the releases before it were built on the untagged upstream commit `60990b12`, as the [upstream-sync report](/docs/project/upstream-sync/) records. The kernel and `siderolabs/pkgs` package base stay upstream. The default kubelet image remains `ghcr.io/siderolabs/kubelet`. The optional HeimdallOS kubelet build remains available, but this change does not select it for users.

HeimdallOS focuses on open replacements for Sidero's closed services, a small patch series of fixes, and checks with public reports. The in-cluster discovery service replaces the hosted discovery service because its server is under the Business Source License; the replacement is Apache-2.0 software. Image-builder provides an open image-building service. HeimdallOS keeps its own build, signing and release pipeline.

The separate package-base effort is parked as a fallback if upstream closes its licence. This release does not claim an independent kernel or package base.

## Names shown to people

The OS name comes from `version.Name`. It appears in `/etc/os-release`, the banner, installation and boot messages, GRUB and ISO entries, and the ISO label. Release images use HeimdallOS image names.

The [manual QEMU run](https://github.com/HeimdallOS/heimdall/actions/runs/49062451118) on 13 December 2026 built `v1.15.0-e2e.136` from `de714598`. The recording read this from a booted control plane node:

```console
$ talosctl read /etc/os-release
NAME="HeimdallOS"
ID=heimdallos
ID_LIKE=talos
VERSION_ID=v1.15.0-e2e.136
PRETTY_NAME="HeimdallOS (v1.15.0-e2e.136)"
HOME_URL="https://heimdallos.github.io/"
BUG_REPORT_URL="https://github.com/HeimdallOS/heimdall/issues"
VENDOR_NAME="The HeimdallOS Authors"
VENDOR_URL="https://heimdallos.github.io/"
$ talosctl get kubeletspec -o jsonpath={.spec.image}
ghcr.io/siderolabs/kubelet:v1.38.0-rc.1
```

![OS identity and the upstream kubelet image](branding.gif)

[Terminal recording](branding.cast) · [Run report](/reports/2026-12-13-os-branding/)

This is branch evidence, not the published heimdall.2 release. The run passed the short integration suite and node API checks with BIOS boot. Physical UEFI firmware and the release ISO were not exercised by this run.

## Hostnames and kubelet

Automatic hostnames keep upstream behaviour, including the `talos-` prefix. The node identity has no new `hostnamePrefix` field. Existing configurations and identities do not need migration for this change.

The kubelet default remains `ghcr.io/siderolabs/kubelet`, and `upgrade-k8s` keeps that upstream default. Selecting another kubelet image is an explicit configuration choice.

## What stays and why

HeimdallOS keeps the Talos API and the machine configuration format compatible, so every name that a client, a configuration file or a running node depends on stays as it is:

- the resource types and API groups under `*.talos.dev`, such as `members.cluster.talos.dev`, and the labels and annotations `talos.dev/*`, `networking.talos.dev/*`, `cluster.talos.dev/*` and `extensions.talos.dev/*` that the node puts on Kubernetes objects;
- the API wire format and its certificate authority, including the `--talos` selector accepted by the old client;
- `talosctl`, its flags such as `--talos-version`, the `talosconfig` file, the `~/.talos` directory and the `TALOSCONFIG` variable;
- the machine configuration fields and the kernel parameters such as `talos.config` and `talos.platform`;
- the Kubernetes objects that the node creates and finds again by name: the `talos` Service in the `default` namespace, the `talos-bootstrap-manifests-inventory` ConfigMap and the `talos` field manager of server-side apply;
- `ID_LIKE=talos` in `/etc/os-release` (its `NAME` and `ID` are HeimdallOS), and the `talos-time`, `talos-level` and `talos-service` fields of the JSON logs that a node sends, which log pipelines parse;
- UKI filenames that the bootloader uses to select existing installations and rollback images; the UEFI menu description can change while those paths remain valid;
- the `-talos` suffix of the kernel version, which comes from the kernel package that HeimdallOS still takes from Sidero and which system extensions are built against.

The Go module path, proto packages, gRPC metadata keys and other wire identifiers remain unchanged. They are compatibility contracts, not product branding.

The command name remains `talosctl`. HeimdallOS is developing a thin Apache-2.0 alias over the kubectl node API so supported operations use Kubernetes permissions and audit logs through one node interface, instead of maintaining a separate client implementation. The alias was not ready for v1.15.0-heimdall.2, so the releases up to v1.15.0-heimdall.4 ship the HeimdallOS build of the full client, with the confirmation and quorum checks of `reset` and `wipe`. The node API itself already serves node state, logs, reboot, reset and upgrade, as [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows; the alias is tracked in [issue #15](https://github.com/HeimdallOS/heimdall/issues/15).

## Frequently asked questions

### Will the release rename my nodes or change the kubelet repository?

No. The upstream hostname behaviour and kubelet default stay in place.

### Why do some identifiers still contain talos?

Clients, scripts and stored configurations depend on those identifiers. Changing them would break compatibility without changing what the node does.

### Does HeimdallOS build a different kernel or package base?

No. It keeps the upstream kernel and package base and applies its patch series to the upstream Talos release.

See [Why HeimdallOS](/docs/explanation/why-heimdallos/) for the project scope.

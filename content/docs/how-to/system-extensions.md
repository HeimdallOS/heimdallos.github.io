---
title: Add a system extension to a running node
description: Build an installer image that contains a system extension, such as the iSCSI tools, and upgrade a running node to it.
weight: 80
---
The root file system of a HeimdallOS node is read-only and contains only what the node needs to run Kubernetes. Software that has to run on the host itself, such as the iSCSI daemon that Longhorn or OpenEBS need, a firmware package or a GPU driver, is added as a system extension: a container image whose files are merged into the root file system at boot. Extensions are part of the boot image, not of the machine configuration, so adding one means building an installer image that contains it and upgrading the node to that image. This guide adds the `iscsi-tools` extension to a running worker.

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff), nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8` and the imager `ghcr.io/heimdallos/imager:v1.15.0-dev.8`, a test build made before the first release. All output on this page comes from that run; the recording is [extensions.cast](extensions.cast).

## Before you start

You need:

- a running cluster and `talosctl` access to it; the [first cluster tutorial](/docs/tutorials/first-cluster/) creates one in QEMU, and the worker on this page is `10.5.0.5`;
- a Linux machine with Docker to run the imager, the HeimdallOS tool that builds boot images;
- a container registry that the nodes can pull from, where the new installer image is stored. Here it is a `registry:2` container on the QEMU host, `10.5.0.1`;
- [crane](https://github.com/google/go-containerregistry/tree/main/cmd/crane) to push the image.

HeimdallOS does not publish its own extension images yet, so this guide uses the `iscsi-tools` image from the [siderolabs/extensions](https://github.com/siderolabs/extensions) repository, which is published under the Mozilla Public License. An extension declares which system versions it works with; the imager checks it, and version v0.2.0 of `iscsi-tools` was accepted for v1.15.0-dev.8.

## See which extensions the node has

```console
$ talosctl -n 10.5.0.5 get extensions
NODE   NAMESPACE   TYPE   ID   VERSION   NAME   VERSION
```

The list is empty: the node runs the plain installer image. Choose the extension version:

```console
$ crane ls ghcr.io/siderolabs/iscsi-tools | grep -v sha256 | tail -3
v0.1.5
v0.1.6
v0.2.0
```

## Build an installer image with the extension

The imager takes the kernel, the initramfs and the base installer of its own version, adds the extensions you list with `--system-extension-image`, and writes an installer image as a tar file. Use the imager of the same version as the nodes, so that the upgrade changes nothing but the extensions:

```console
$ docker run --rm -t -v ~/imager-out:/out ghcr.io/heimdallos/imager:v1.15.0-dev.8 installer \
    --system-extension-image ghcr.io/siderolabs/iscsi-tools:v0.2.0
Unable to find image 'ghcr.io/heimdallos/imager:v1.15.0-dev.8' locally
v1.15.0-dev.8: Pulling from heimdallos/imager
...
Status: Downloaded newer image for ghcr.io/heimdallos/imager:v1.15.0-dev.8
skipped pulling overlay (no overlay)
profile ready:
arch: amd64
platform: metal
secureboot: false
name: HeimdallOS
version: v1.15.0-dev.8
input:
  kernel:
    path: /usr/install/amd64/vmlinuz
  initramfs:
    path: /usr/install/amd64/initramfs.xz
  sdStub:
    path: /usr/install/amd64/systemd-stub.efi
  sdBoot:
    path: /usr/install/amd64/systemd-boot.efi
  baseInstaller:
    imageRef: ghcr.io/heimdallos/installer-base:v1.15.0-dev.8
  systemExtensions:
    - imageRef: ghcr.io/siderolabs/iscsi-tools:v0.2.0
output:
  kind: installer
  outFormat: raw
initramfs ready
kernel command line: talos.platform=metal console=tty0 slab_nomerge pti=on consoleblank=0 printk.devkmsg=on selinux=1 module.sig_enforce=1 proc_mem.force_override=never
UKI ready
installer container image ready
output asset path: /out/installer-amd64.tar
$ ls -lh ~/imager-out
total 140M
-rw-r--r-- 1 root root 140M Dec 11 13:41 installer-amd64.tar
```

To add several extensions, repeat `--system-extension-image` once for each.

## Push the image to a registry the nodes can reach

```console
$ docker run -d --name images -p 5005:5000 registry:2
cde5306d285c006635af2c587556f419bcbf3365910db22af43bdc2c7862dc7e
$ crane push --insecure ~/imager-out/installer-amd64.tar 10.5.0.1:5005/heimdallos/installer-iscsi:v1.15.0-dev.8
2026/12/11 13:42:08 pushed blob: sha256:652e5c4ce3ed390ac2688668422631ffe19b5f571e812eec5b858ec3cd31dfd4
2026/12/11 13:42:16 pushed blob: sha256:d80f9207f403d8b0b9bbbe5af8db0cdf2426b83728a656653c3ea31309b6fc9e
2026/12/11 13:42:16 pushed blob: sha256:63019d4645e6411d422d466d8df8fa6e683c17f9800180f50220760372a561f8
2026/12/11 13:42:17 10.5.0.1:5005/heimdallos/installer-iscsi:v1.15.0-dev.8: digest: sha256:8dca2c654741fd1e7bc61d05c1a1bd290f07d320f9393d38fce638f8e4c8dee4 size: 594
10.5.0.1:5005/heimdallos/installer-iscsi@sha256:8dca2c654741fd1e7bc61d05c1a1bd290f07d320f9393d38fce638f8e4c8dee4
```

This test registry has no TLS, so the node has to be told to use plain HTTP for it. A [RegistryMirrorConfig](/docs/reference/configuration/cri/registrymirrorconfig/) document for the registry with an `http://` endpoint does that. If your registry has TLS and needs a password, configure it as the [registries guide](/docs/how-to/registries/) shows instead.

```console
$ cat local-registry.yaml
apiVersion: v1alpha1
kind: RegistryMirrorConfig
name: 10.5.0.1:5005
endpoints:
  - url: http://10.5.0.1:5005
$ talosctl -n 10.5.0.5 patch machineconfig --patch @local-registry.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

## Upgrade the node to the new image

`talosctl upgrade` pulls the installer image on the node, writes the new boot files next to the current ones, drains the Kubernetes node and reboots it:

```console
$ talosctl -n 10.5.0.5 upgrade --image 10.5.0.1:5005/heimdallos/installer-iscsi:v1.15.0-dev.8 --progress plain
10.5.0.5 upgrade image: 10.5.0.1:5005/heimdallos/installer-iscsi:v1.15.0-dev.8
10.5.0.5: pulled image 10.5.0.1:5005/heimdallos/installer-iscsi@sha256:8dca2c654741fd1e7bc61d05c1a1bd290f07d320f9393d38fce638f8e4c8dee4
10.5.0.5: 2026/12/11 13:42:31 running Talos installer v1.15.0-dev.8
10.5.0.5: 2026/12/11 13:42:31 running pre-flight checks
10.5.0.5: 2026/12/11 13:42:31 host Talos version: v1.15.0-dev.8
10.5.0.5: 2026/12/11 13:42:31 all pre-flight checks successful
10.5.0.5: 2026/12/11 13:42:31 probing bootloader on "/dev/vda"
10.5.0.5: 2026/12/11 13:42:31 GRUB: default entry: "A", booted entry: "A"
10.5.0.5: 2026/12/11 13:42:31 found GRUB bootloader on "/dev/vda"
10.5.0.5: 2026/12/11 13:42:31 copying from io reader to /boot/B/vmlinuz
10.5.0.5: 2026/12/11 13:42:31 copying from io reader to /boot/B/initramfs.xz
...
10.5.0.5: 2026/12/11 13:42:34 installation of v1.15.0-dev.8 complete
10.5.0.5: Exit code: 0
10.5.0.5: upgrade completed
cfg-worker-1: cordoning node
cfg-worker-1: node cordoned
cfg-worker-1: draining node
cfg-worker-1: evicting pod kube-system/coredns-55bf4867fd-zhrw4
cfg-worker-1: evicting pod kube-system/coredns-55bf4867fd-2sxbd
cfg-worker-1: evicted pod kube-system/coredns-55bf4867fd-2sxbd
cfg-worker-1: evicted pod kube-system/coredns-55bf4867fd-zhrw4
cfg-worker-1: node drained
...
    * 10.5.0.5: post check passed
cfg-worker-1: waiting for node to become Ready
cfg-worker-1: uncordoning node
cfg-worker-1: node uncordoned
```

The node boots from slot `B`, where the new files were written, and keeps slot `A` with the previous image. If the new image does not boot, `talosctl rollback` returns the node to slot `A`. The node in this guide boots with BIOS, so the installer updated GRUB; on a UEFI machine it updates systemd-boot instead. The installer still names itself "Talos installer" in its log, which HeimdallOS has not renamed yet.

## Check the extension

```console
$ talosctl -n 10.5.0.5 get extensions
NODE       NAMESPACE   TYPE              ID   VERSION   NAME          VERSION
10.5.0.5   runtime     ExtensionStatus   0    1         iscsi-tools   v0.2.0
$ talosctl -n 10.5.0.5 services | grep -E 'SERVICE|ext-'
NODE       SERVICE      STATE     HEALTH   LAST CHANGE   LAST EVENT
10.5.0.5   ext-iscsid   Running   ?        34s ago       Started task ext-iscsid (PID 680) for container ext-iscsid
$ talosctl -n 10.5.0.5 version | grep -A2 Server
Server:
	NODE:        10.5.0.5
	Tag:         v1.15.0-dev.8
```

The extension is installed, its service `ext-iscsid` runs, and the system version did not change. A service of an extension has no health check of its own, so `HEALTH` shows `?`.

![Building the installer image and upgrading the node, played at twice the real speed](extensions.gif)

## Keep the extension on future installs and upgrades

The extension lives in the boot image, not in the machine configuration, so every image the node installs later has to contain it too. Put the image with the extension into the `installer.image` field of [UnattendedInstallConfig](/docs/reference/configuration/runtime/unattendedinstallconfig/), which the node uses when it installs itself, for example after a reset. For an upgrade to a new version, build a new installer with the imager of that version and the same `--system-extension-image` list, and pass it to `talosctl upgrade --image`.

## Remove the extension

Upgrade the node to an image without the extension, for example the plain installer it was installed from. The output is shortened to its last lines:

```console
$ talosctl -n 10.5.0.5 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8 --progress plain 2>&1 | tail -4
"10.5.0.5": post check passed
cfg-worker-1: waiting for node to become Ready
cfg-worker-1: uncordoning node
cfg-worker-1: node uncordoned
$ talosctl -n 10.5.0.5 get extensions
NODE   NAMESPACE   TYPE   ID   VERSION   NAME   VERSION
```

Also set `installer.image` back to the plain installer, and remove the `RegistryMirrorConfig` document for the test registry with `$patch: delete` when you no longer need it.


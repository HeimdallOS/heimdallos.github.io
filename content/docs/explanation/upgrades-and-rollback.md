---
title: "Upgrades and rollback: what happens on the node"
description: How a HeimdallOS node installs a new version next to the running one, switches to it on reboot, and how a rollback switches back.
weight: 20
---
A HeimdallOS node never changes its operating system in place. The system disk keeps two copies of the boot files, the kernel and the initramfs, and the node runs from one of them. An upgrade writes the new version into the other copy and tells the bootloader to start it on the next boot; a rollback tells the bootloader to start the old copy again. Because the running system is a read-only image loaded from those files, switching between two versions is a matter of choosing which pair of files to boot. This page explains each step and shows what we saw on a node while recording the [upgrade guide](/docs/how-to/upgrade-heimdallos/).

## The disk layout

HeimdallOS installs itself on one disk, the system disk, and splits it into partitions with fixed labels. The table below lists them as the worker of our test cluster reported them with `talosctl get discoveredvolumes`:

```console
$ talosctl -n 10.5.0.5 get discoveredvolumes
NODE       NAMESPACE   TYPE               ID      VERSION   TYPE        SIZE     DISCOVERED   LABEL       PARTITIONLABEL
10.5.0.5   runtime     DiscoveredVolume   loop0   1         disk        91 MB    squashfs
10.5.0.5   runtime     DiscoveredVolume   sda     1         disk        2.1 GB
10.5.0.5   runtime     DiscoveredVolume   vda     1         disk        8.6 GB   gpt
10.5.0.5   runtime     DiscoveredVolume   vda1    1         partition   105 MB   vfat         EFI         EFI
10.5.0.5   runtime     DiscoveredVolume   vda2    1         partition   1.0 MB                            BIOS
10.5.0.5   runtime     DiscoveredVolume   vda3    1         partition   2.1 GB   xfs          BOOT        BOOT
10.5.0.5   runtime     DiscoveredVolume   vda4    1         partition   1.0 MB   talosmeta                META
10.5.0.5   runtime     DiscoveredVolume   vda5    1         partition   105 MB   xfs          STATE       STATE
10.5.0.5   runtime     DiscoveredVolume   vda6    1         partition   6.3 GB   xfs          EPHEMERAL   EPHEMERAL
```

The system disk is `vda`. `loop0` is the root file system of the running version, a read-only squashfs image unpacked from the initramfs, and `sda` is an extra empty disk of our test machine.

The partitions that matter for an upgrade are these:

- `BOOT` holds the bootloader configuration and two directories, `A` and `B`. Each directory contains one kernel (`vmlinuz`) and one initramfs (`initramfs.xz`), which together are one complete version of the operating system.
- `META` is a small partition of key-value records that the node keeps across reboots and upgrades, such as the image the node was installed from.
- `STATE` holds the machine configuration. An upgrade does not touch it, so the node comes back with the same configuration, the same certificates and the same identity.
- `EPHEMERAL` holds the data of the running system: the etcd database on a control plane node, container images, and the data of pods that use the node's disk. An upgrade keeps it as well.

On a machine that boots with UEFI and systemd-boot (the boot method used with Secure Boot), the two copies are two unified kernel images in the `EFI` partition instead of the `A` and `B` directories, and an EFI variable selects which one starts. The steps below are the same; only the way the bootloader is told what to boot differs.

## What `talosctl upgrade` does

`talosctl upgrade --image <installer image>` runs these steps, and the progress output in the upgrade guide shows each of them:

1. `talosctl` checks the versions of the target nodes and, unless you pass `--force`, that etcd is healthy, because a control plane node leaves etcd for the duration of its reboot.
2. It asks the node to pull the installer image. The installer image contains the new kernel, the new initramfs and the program that writes them to disk.
3. The node runs the installer in a container. The installer reads the bootloader configuration and picks as its target the copy the node is not running from: a node booted from `A` gets the new version in `B`, and the other way round. It copies the new kernel and initramfs into that directory, writes a bootloader configuration in which the new copy is the default entry and the running copy is the fallback, and records the result in `META`. The running copy is left as it was.
4. `talosctl` cordons the Kubernetes node and evicts its pods, honouring pod disruption budgets. You can skip this with `--drain=false`.
5. The node stops its services, unmounts its volumes and reboots. Where the kernel allows it, the node starts the new kernel with kexec, which skips the firmware and saves a minute or more on physical servers.
6. The new version boots, mounts `STATE` and `EPHEMERAL`, starts its services and rejoins etcd and Kubernetes. `talosctl` waits for that, then uncordons the node.

The installer chooses the target from the entry the node actually booted, not from the entry the configuration calls the default. This matters after an operator has picked the older entry by hand in the boot menu: the next upgrade then overwrites the entry that failed, not the one the node is running.

Our worker booted from `A` before the upgrade; its kernel command line ended with `BOOT_IMAGE=/A/vmlinuz`. During the upgrade, the installer printed:

```text
running Talos installer v1.15.0-dev.8
running pre-flight checks
host Talos version: v1.15.0-dev.7
all pre-flight checks successful
probing bootloader on "/dev/vda"
GRUB: default entry: "A", booted entry: "A"
found GRUB bootloader on "/dev/vda"
copying from io reader to /boot/B/vmlinuz
copying from io reader to /boot/B/initramfs.xz
writing /boot/grub/grub.cfg to disk
executing: grub-install --boot-directory=/boot --removable --efi-directory=/boot/EFI /dev/vda
META: loading from /dev/vda4
META: loaded 1 keys
META: saving to /dev/vda4
META: saved 3 keys
installation of v1.15.0-dev.8 complete
```

The installer still calls itself the Talos installer, because this message comes from code inherited from Talos. The node then rebooted with kexec; its console shows the new kernel loaded from the `B` directory, without a pass through the firmware:

```text
[  381.642816] [talos] prepared kexec environment kernel="/boot/B/vmlinuz" initrd="/boot/B/initramfs.xz" cmdline="talos.platform=metal console=tty0 ..."
[  381.798699] kexec_core: Starting new kernel
[    0.000000] Linux version 7.3.8-talos (root@buildkitsandbox) (clang version 23.1.7, LLD 23.1.7) #1 SMP PREEMPT_DYNAMIC Wed Dec  9 06:16:41 UTC 2026
```

Seven seconds after the new kernel started, the node reported that it was running and ready, and cleared the marker that the installer had left in `META`:

```text
[    6.429563] [talos] boot sequence: done: 2.364855289s
[    7.221098] [talos] machine is running and ready
[    7.226102] [talos] removing fallback entry
[    7.226185] [talos] META: saving to /dev/vda4
```

That marker is the automatic part of the rollback. Until the new version reaches the running and ready state, `META` holds the label of the previous boot entry. If the boot sequence of the new version fails before that point, the node switches the bootloader back to the previous entry and reboots into the old version without any command from you. Once the node is ready, the marker is removed and the node stays on the new version; the message says "removing fallback entry", but the previous version stays on the disk, and `talosctl rollback` can still return to it.

## What `talosctl rollback` does

`talosctl rollback` does not download or install anything. The node mounts the `BOOT` partition, swaps the default and fallback entries in the bootloader configuration and reboots. The previous version is still in its directory, so the node starts it at once. On a systemd-boot machine the node sets the `LoaderEntryDefault` EFI variable to the other unified kernel image instead.

We saw this on the worker of our test cluster. After the upgrade, the kernel command line of the node ended with `BOOT_IMAGE=/B/vmlinuz`, so it ran the new version from slot B. When we called `talosctl rollback`, the node logged the request and rebooted into slot A through kexec:

```console
[   15.863553] [talos] rollback via API received
[   15.913097] [talos] reboot sequence: 16 phase(s)
[   16.928322] [talos] probing bootloader on "/dev/vda"
[   16.958676] [talos] found GRUB bootloader on "/dev/vda"
[   18.308610] [talos] prepared kexec environment kernel="/boot/A/vmlinuz" initrd="/boot/A/initramfs.xz" ...
[   18.479710] kexec_core: Starting new kernel
```

After the reboot, the command line ended with `BOOT_IMAGE=/A/vmlinuz` and the node reported the previous version, v1.15.0-dev.7. Nothing had to be downloaded, so the node came back as fast as after an ordinary reboot.

Two consequences follow from this design. First, only one previous version is kept: after two upgrades, the version before the previous one is gone, and a rollback returns to the version you upgraded from last. Second, a rollback changes only the operating system. The machine configuration in `STATE` and the data in `EPHEMERAL` stay as the newer version left them, so a rollback does not undo configuration changes, and it cannot undo changes that the newer version made to data, such as an etcd database format.

## What an upgrade does not change

An upgrade of HeimdallOS does not upgrade Kubernetes. The Kubernetes version is part of the machine configuration (the images of the API server, the controller manager, the scheduler, kube-proxy and the kubelet), and it changes only when you create a `KubernetesUpgrade` with `kubectl` or run `talosctl upgrade-k8s`, as [Upgrade Kubernetes](/docs/how-to/upgrade-kubernetes/) describes. You can therefore upgrade the operating system and Kubernetes at different times, as long as each HeimdallOS version supports the Kubernetes version you run.

An upgrade does not change the machine configuration either, including the `machine.install.image` field. That field tells the node which installer to use when it installs itself on an empty disk. After an upgrade it still names the old version, so a node that you reset or replace later installs the old version unless you change the field first. The guide on [replacing a control plane node](/docs/how-to/replace-control-plane-node/) shows this case.

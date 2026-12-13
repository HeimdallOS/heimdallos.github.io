---
title: Encrypt disks with a TPM
description: Seal the keys of the STATE and EPHEMERAL volumes in the TPM of the node, what the node needs for it, and what happened when we tried it in a nested QEMU virtual machine.
weight: 30
---
With a static passphrase, as in the [disks and volumes guide](/docs/how-to/disks-and-volumes/), the key that unlocks the system volumes is part of the machine configuration. A key sealed in a TPM, the security chip on the mainboard, stays on the machine instead: the node generates a random key, encrypts it with the TPM, and the TPM releases it only to the same machine booted the expected way. A disk taken out of the machine cannot be unlocked anywhere else, and nobody has to keep a passphrase.

This page shows the configuration and explains what the node needs. It has no successful run yet: both attempts below, in a QEMU virtual machine that itself runs inside a virtual machine, stopped in the UEFI firmware before the kernel started.

!!! note "Which images this page uses"
    The attempts were recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff) and images `v1.15.0-dev.8`. The recordings are [tpm-kernel.cast](tpm-kernel.cast) and [tpm-uki.cast](tpm-uki.cast).

## What the node needs

The configuration is short: a `tpm` key in the `encryption` section of [VolumeConfig](/docs/reference/configuration/block/volumeconfig/) for each volume.

```yaml
apiVersion: v1alpha1
kind: VolumeConfig
name: STATE
encryption:
  provider: luks2
  keys:
    - slot: 0
      tpm: {}
---
apiVersion: v1alpha1
kind: VolumeConfig
name: EPHEMERAL
encryption:
  provider: luks2
  keys:
    - slot: 0
      tpm: {}
```

What the node needs to use it follows from the HeimdallOS code that seals the key (`internal/pkg/secureboot/tpm2` in the [heimdall repository](https://github.com/HeimdallOS/heimdall)). The TPM keeps measurements of the boot in registers called PCRs. The sealed key is bound to PCR 7, which holds the Secure Boot state, unless you change the list in `tpm.options.pcrs`, and to a signed policy for PCR 11, where systemd-stub measures the unified kernel image (UKI) that it boots. The node reads the public key for that policy from the UKI. So the node must boot a UKI that the imager built with that key, through UEFI, and have a TPM 2.0. A node that boots a kernel and an initramfs directly, as the QEMU clusters in the other guides do, cannot seal the key. The imager adds that key only when it builds a signed UKI for Secure Boot; a UKI from the plain `metal` profile does not have it.

Like the passphrase, the key is set up when the volumes are created on the first boot after installation, so the documents belong in the configuration the node is installed with. For volumes other than `STATE`, the `lockToState` option also ties the key to a random value stored in `STATE`, so that the volume cannot be unlocked if someone replaces `STATE`.

## First attempt: UEFI with a directly booted kernel

The first attempt created a one-node QEMU cluster with UEFI firmware and an emulated TPM, booting the kernel and initramfs directly:

```console
$ cd ~ && sudo --preserve-env=HOME talosctl cluster create dev --name tpm --controlplanes 1 --workers 0 \
    --vmlinuz-path images/vmlinuz --initrd-path images/initramfs.xz \
    --install-image ghcr.io/heimdallos/installer:v1.15.0-dev.8 \
    --cni-bundle-url https://github.com/siderolabs/talos/releases/download/v1.14.8/talosctl-cni-bundle-amd64.tar.gz \
    --with-uefi=true --with-tpm2 --wait-timeout 15m \
    --config-patch @patches/tpm-volumes.yaml; sudo chown -R $USER: ~/.talos ~/.kube; cd ~/patches
generating PKI and tokens
creating state directory in "/home/demo/.talos/clusters/tpm"
creating network tpm
creating load balancer
creating dnsd
creating controlplane nodes
creating dhcpd
creating worker nodes
waiting for Talos API (to bootstrap the cluster)
bootstrap error: 3 error(s) occurred:
	rpc error: code = DeadlineExceeded desc = context deadline exceeded while waiting for connections to become ready
	rpc error: code = Unavailable desc = connection error: desc = "transport: Error while dialing: dial tcp 10.5.0.2:50000: connect: no route to host"
	timeout
```

The node never asked for an address. Its serial console log held only the QEMU command line, and QEMU used a full processor core for the whole time, so the firmware did not hand over to the kernel. This attempt could not have sealed the key in any case, because it did not boot a UKI.

## Second attempt: UEFI with a UKI

The imager builds a UKI with the `metal` profile and `--output-kind uki`, and `talosctl cluster create` boots it with `--uki-path`:

```console
$ zstd -d -f -q ~/uki-out/metal-amd64-uki.efi.zst -o ~/uki-out/metal-amd64-uki.efi && ls -lh ~/uki-out/metal-amd64-uki.efi
-rw-r--r-- 1 demo demo 110M Dec 11 14:29 /home/demo/uki-out/metal-amd64-uki.efi
$ cd ~ && sudo --preserve-env=HOME talosctl cluster create dev --name tpm --controlplanes 1 --workers 0 \
    --uki-path uki-out/metal-amd64-uki.efi \
    --install-image ghcr.io/heimdallos/installer:v1.15.0-dev.8 \
    --cni-bundle-url https://github.com/siderolabs/talos/releases/download/v1.14.8/talosctl-cni-bundle-amd64.tar.gz \
    --with-uefi=true --with-tpm2 --wait-timeout 15m \
    --config-patch @patches/tpm-volumes.yaml; sudo chown -R $USER: ~/.talos ~/.kube; cd ~/patches
...
waiting for Talos API (to bootstrap the cluster)
bootstrap error: 3 error(s) occurred:
	rpc error: code = DeadlineExceeded desc = context deadline exceeded while waiting for connections to become ready
	rpc error: code = Unavailable desc = connection error: desc = "transport: Error while dialing: dial tcp 10.5.0.2:50000: connect: no route to host"
	timeout
$ ps -o etime,pcpu,comm -C qemu-system-x86_64
    ELAPSED %CPU COMMAND
      10:00  100 qemu-system-x86
$ sudo tail -c 400 ~/.talos/clusters/tpm/tpm-controlplane-1.log
m0 -kernel uki-out/metal-amd64-uki.efi -append slab_nomerge pti=on consoleblank=0 printk.devkmsg=on selinux=1 module.sig_enforce=1 proc_mem.force_override=never console=ttyS0 reboot=k panic=1 talos.shutdown=halt talos.platform=metal talos.config=http://10.5.0.1:39437/config.yaml -smbios type=11,value=io.systemd.stub.kernel-cmdline-extra=console=ttyS0 talos.config=http://10.5.0.1:39437/config.yaml
```

The result was the same: no output on the console after the QEMU command line, a busy processor and no network. This UKI came from the plain `metal` profile and has no PCR public key, so even a successful boot would not have sealed the key. The attempt answered a narrower question: whether a UKI gets further in the firmware than a directly booted kernel. It did not.

![The second attempt, played at twice the real speed](tpm-uki.gif)

Both attempts ran on a KubeVirt virtual machine with nested virtualization. The same host boots HeimdallOS nodes in QEMU with BIOS firmware without problems, which is how every other guide in this section was recorded, so both failures point to the UEFI firmware under nested virtualization in this environment. The next run will be on a machine where QEMU has direct access to hardware virtualization, or on hardware with a TPM, with a UKI built for Secure Boot.

## How to check the result on a node that boots this way

When the node boots, `talosctl get volumestatus STATE -o yaml` and the same command for `EPHEMERAL` show `encryptionProvider: luks2` for both volumes, and `talosctl get securitystate -o yaml` shows in `secureBoot`, `bootedWithUKI` and `pcrSigningKeyFingerprint` whether Secure Boot is on, whether the node booted a UKI, and which PCR signing key that UKI carried. The second attempt above ran the first command and got `no route to host`, because the node never came up.

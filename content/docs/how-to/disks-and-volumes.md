---
title: Manage disks, user volumes and disk encryption
description: List the disks of a node, put user volumes on extra disks, set the size of the EPHEMERAL volume, and encrypt the system volumes with a static key.
weight: 40
---
A HeimdallOS node installs itself to one disk and splits it into system volumes. Two of them matter to you. `STATE` holds the machine configuration and is small. `EPHEMERAL` holds everything the node writes at run time: container images, pod logs, the data of `emptyDir` volumes and of etcd on control plane nodes. By default `EPHEMERAL` takes all the space that is left on the system disk. Other disks stay untouched until the configuration says what to do with them.

This guide shows how to see the disks, how to give workloads their own volumes on extra disks, how to limit and later change the size of `EPHEMERAL`, and how to encrypt `STATE` and `EPHEMERAL`. Encryption with a key sealed in a TPM has [its own page](/docs/how-to/disk-encryption/).

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff) and nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8`, a test build made before the first release. All output on this page comes from that run; the recording is [storage.cast](storage.cast).

## Before you start

You need `talosctl` and `kubectl`. This guide creates a QEMU cluster as in the [first cluster tutorial](/docs/tutorials/first-cluster/), with one control plane node and one worker, `10.5.0.3`, that has a 10 GiB system disk and two extra disks of 4 GiB. On real hardware, use the same documents with your own disk selectors.

## Encrypt the system volumes and limit EPHEMERAL

Encryption and size of a system volume take effect when the volume is created, which for `STATE` and `EPHEMERAL` is the first boot after installation. So they belong in the configuration the node is installed with. Here they are a patch for the worker with two [VolumeConfig](/docs/reference/configuration/block/volumeconfig/) documents, one per volume:

```console
$ cat system-volumes.yaml
apiVersion: v1alpha1
kind: VolumeConfig
name: STATE
encryption:
  provider: luks2
  keys:
    - slot: 0
      static:
        passphrase: lab-state-passphrase
---
apiVersion: v1alpha1
kind: VolumeConfig
name: EPHEMERAL
provisioning:
  maxSize: 4GiB
encryption:
  provider: luks2
  keys:
    - slot: 0
      static:
        passphrase: lab-ephemeral-passphrase
```

`provider: luks2` formats the partition with LUKS2, the standard Linux disk encryption, and each entry in `keys` fills one key slot. A `static` key is a passphrase stored in the machine configuration. It protects the data on a disk that is taken out of the machine, but anyone who can read the configuration through the node API can read the passphrase. `maxSize` limits `EPHEMERAL` to 4 GiB, leaving the rest of the system disk free.

The patch is passed with `--config-patch-worker` when the cluster is created; with `talosctl gen config` the flag has the same name:

```console
$ cd ~ && sudo --preserve-env=HOME talosctl cluster create dev --name disks --controlplanes 1 --workers 1 \
    --vmlinuz-path images/vmlinuz --initrd-path images/initramfs.xz \
    --install-image ghcr.io/heimdallos/installer:v1.15.0-dev.8 \
    --cni-bundle-url https://github.com/siderolabs/talos/releases/download/v1.14.8/talosctl-cni-bundle-amd64.tar.gz \
    --with-uefi=false --disk 10240 --extra-disks 2 --extra-disks-size 4096 \
    --config-patch-worker @patches/system-volumes.yaml >/dev/null 2>&1; sudo chown -R $USER: ~/.talos ~/.kube; cd ~/patches; kubectl get nodes
NAME                   STATUS   ROLES           AGE   VERSION
disks-controlplane-1   Ready    control-plane   76s   v1.38.0-rc.1
disks-worker-1         Ready    <none>          88s   v1.38.0-rc.1
```

## List the disks and volumes

```console
$ talosctl -n 10.5.0.3 get disks
NODE       NAMESPACE   TYPE   ID      VERSION   SIZE     READ ONLY   TRANSPORT   ROTATIONAL   WWID                                                          MODEL           SERIAL
10.5.0.3   runtime     Disk   dm-0    5         88 MB    false       dm          true
10.5.0.3   runtime     Disk   dm-1    4         4.3 GB   false       dm          true
10.5.0.3   runtime     Disk   loop0   2         91 MB    true
10.5.0.3   runtime     Disk   sda     2         4.3 GB   false       sata        true         t10.ATA     QEMU HARDDISK                           QM00001   QEMU HARDDISK   QM00001
10.5.0.3   runtime     Disk   sdb     2         4.3 GB   false       sata        true         t10.ATA     QEMU HARDDISK                           QM00003   QEMU HARDDISK   QM00003
10.5.0.3   runtime     Disk   vda     2         11 GB    false       virtio      true
```

`vda` is the system disk, and `sda` and `sdb` are the two extra disks, which QEMU attached as SATA disks. `dm-0` and `dm-1` are the opened encrypted volumes, and `loop0` is the read-only image of the root file system. The system volumes, with the shorter directory entries left out:

```console
$ talosctl -n 10.5.0.3 get volumestatuses
NODE       NAMESPACE   TYPE           ID                                  VERSION   TYPE        PHASE   LOCATION    SIZE
...
10.5.0.3   runtime     VolumeStatus   EPHEMERAL                           3         partition   ready   /dev/vda6   4.3 GB
10.5.0.3   runtime     VolumeStatus   META                                3         partition   ready   /dev/vda4   1.0 MB
10.5.0.3   runtime     VolumeStatus   STATE                               6         partition   ready   /dev/vda5   105 MB
```

`EPHEMERAL` is 4 GiB, shown as 4.3 GB in decimal units, and both volumes are encrypted:

```console
$ talosctl -n 10.5.0.3 get volumestatus EPHEMERAL -o yaml | grep -E 'phase|location|prettySize|encryptionProvider'
    phase: running
    phase: ready
    location: /dev/vda6
    prettySize: 4.3 GB
    encryptionProvider: luks2
$ talosctl -n 10.5.0.3 get volumestatus STATE -o yaml | grep -E 'phase|location|prettySize|encryptionProvider'
    phase: running
    phase: ready
    location: /dev/vda5
    prettySize: 105 MB
    encryptionProvider: luks2
```

## Put user volumes on the extra disks

A [UserVolumeConfig](/docs/reference/configuration/block/uservolumeconfig/) document asks the node for a partition with a file system, mounted at `/var/mnt/<name>`. The `diskSelector` is an expression over the fields that `get disks` shows; here each volume takes one extra disk by its device path. `minSize` and `maxSize` bound the partition, and without `maxSize` it takes the whole free space:

```console
$ cat user-volumes.yaml
apiVersion: v1alpha1
kind: UserVolumeConfig
name: data
provisioning:
  diskSelector:
    match: disk.dev_path == "/dev/sda"
  minSize: 1GiB
---
apiVersion: v1alpha1
kind: UserVolumeConfig
name: logs
provisioning:
  diskSelector:
    match: disk.dev_path == "/dev/sdb"
  minSize: 1GiB
  maxSize: 2GiB
$ talosctl -n 10.5.0.3 patch machineconfig --patch @user-volumes.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.3
Applied configuration without a reboot
$ sleep 10; talosctl -n 10.5.0.3 get volumestatuses | grep -E 'ID|u-'
NODE       NAMESPACE   TYPE           ID                                  VERSION   TYPE        PHASE   LOCATION    SIZE
10.5.0.3   runtime     VolumeStatus   u-data                              2         partition   ready   /dev/sda1   4.3 GB
10.5.0.3   runtime     VolumeStatus   u-logs                              2         partition   ready   /dev/sdb1   2.1 GB
$ talosctl -n 10.5.0.3 get mountstatuses | grep -E 'ID|u-'
NODE       NAMESPACE   TYPE          ID                                  VERSION   SOURCE      TARGET                              FILESYSTEM   VOLUME
10.5.0.3   runtime     MountStatus   u-data                              2         /dev/sda1   /var/mnt/data                       xfs          u-data
10.5.0.3   runtime     MountStatus   u-logs                              2         /dev/sdb1   /var/mnt/logs                       xfs          u-logs
```

The node created both volumes without a reboot, with the `u-` prefix in their names, and formatted them with XFS. A disk selector by device path is fine for a test, but device names can change between boots on real hardware. Select by a stable property instead, such as `disk.serial`, `disk.wwid` or `disk.model`.

A pod reaches a user volume through a `hostPath` volume. The default Pod Security level of the cluster does not allow `hostPath`, so the pod runs in a namespace that allows privileged pods:

```console
$ cat writer.yaml
apiVersion: v1
kind: Pod
metadata:
  name: writer
  namespace: storage-test
spec:
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/hostname: disks-worker-1
  containers:
    - name: writer
      image: busybox:1.37
      command: ["sh", "-c", "date > /data/hello.txt && cat /data/hello.txt"]
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      hostPath:
        path: /var/mnt/data
$ kubectl create namespace storage-test && kubectl label namespace storage-test pod-security.kubernetes.io/enforce=privileged
namespace/storage-test created
namespace/storage-test labeled
$ kubectl apply -f writer.yaml && sleep 20 && kubectl -n storage-test logs writer
pod/writer created
Fri Dec 11 14:32:56 UTC 2026
$ talosctl -n 10.5.0.3 read /var/mnt/data/hello.txt
Fri Dec 11 14:32:56 UTC 2026
```

The file the pod wrote is on the `data` volume. For a storage system such as a local-path provisioner, Longhorn or OpenEBS, point its data directory at a user volume in the same way.

## Change the size of EPHEMERAL later

A larger `maxSize` on a running node is accepted, but the volume keeps its size:

```console
$ cat ephemeral-bigger.yaml
apiVersion: v1alpha1
kind: VolumeConfig
name: EPHEMERAL
provisioning:
  maxSize: 6GiB
$ talosctl -n 10.5.0.3 patch machineconfig --patch @ephemeral-bigger.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.3
Applied configuration without a reboot
$ sleep 10; talosctl -n 10.5.0.3 get volumestatus EPHEMERAL -o yaml | grep -E 'phase|prettySize'
    phase: running
    phase: ready
    prettySize: 4.3 GB
```

The node grows the partition when it next prepares the volume, which happens at boot:

```console
$ talosctl -n 10.5.0.3 reboot
watching nodes: [10.5.0.3]
    * 10.5.0.3: post check passed
$ talosctl -n 10.5.0.3 get volumestatus EPHEMERAL -o yaml | grep -E 'phase|prettySize'
    phase: running
    phase: ready
    prettySize: 6.4 GB
$ talosctl -n 10.5.0.3 get volumestatuses | grep -E 'ID|u-'
NODE       NAMESPACE   TYPE           ID                                  VERSION   TYPE        PHASE   LOCATION    SIZE
10.5.0.3   runtime     VolumeStatus   u-data                              2         partition   ready   /dev/sda1   4.3 GB
10.5.0.3   runtime     VolumeStatus   u-logs                              2         partition   ready   /dev/sdb1   2.1 GB
$ talosctl -n 10.5.0.3 read /var/mnt/data/hello.txt
Fri Dec 11 14:32:56 UTC 2026
```

`EPHEMERAL` is now 6 GiB, still encrypted, and the user volumes and their data survived the reboot. The partition can grow only into free space that follows it on the disk.

![Creating the cluster with encrypted volumes, adding user volumes and growing EPHEMERAL, played at twice the real speed](storage.gif)

## Undo the changes

Delete the test pod and namespace with `kubectl delete namespace storage-test`. To stop using a user volume, remove its `UserVolumeConfig` document with a patch that has the document header and `$patch: delete`. A smaller `maxSize` for `EPHEMERAL` is not undone the same way, because a partition does not shrink. Encryption settings of `STATE` and `EPHEMERAL` are used when the volumes are created, so this guide sets them at installation and does not change them on a running node.

## Troubleshooting

**`talosctl cluster create` never finishes, and `talosctl health` reports `ephemeral partition "/dev/vda6" for node "10.5.0.3" is too small, expected at least 3.8 GiB, actual 3.0 GiB`.** The first attempt of this guide used `maxSize: 3GiB`. The node worked, but the health check that `cluster create` runs requires at least 3.8 GiB of `EPHEMERAL`, so the command waited until its timeout. Use 4 GiB or more.

**`pods "writer" is forbidden: violates PodSecurity "baseline:latest": hostPath volumes`.** The namespace enforces the `baseline` Pod Security level, which forbids `hostPath`. Run such pods in a namespace labelled `pod-security.kubernetes.io/enforce=privileged`, and keep that namespace for trusted workloads only.

**A user volume stays in the `waiting` or `failed` phase.** The disk selector matched no disk. In the first attempt of this guide the selectors used `/dev/vdb` and `/dev/vdc`, but QEMU attached the extra disks as `sda` and `sdb`. Check the names with `talosctl get disks`.

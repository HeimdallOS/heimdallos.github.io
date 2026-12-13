---
title: Reset and wipe a node safely
description: Return a node to an empty state or wipe a disk, with a dry run first, a typed confirmation, and the protection that stops you from breaking etcd quorum.
weight: 150
---
`talosctl reset` erases a node: it leaves the cluster, wipes its system disk or the partitions you choose, and shuts down or reboots. `talosctl wipe disk` erases a disk that the system does not use. You need them to take a machine out of service, to reuse it in another cluster, or to start a broken node from scratch. Because both commands destroy data, `talosctl` shows what it is about to do, asks you to type a confirmation, and refuses a reset that would leave etcd without a majority.

Everything below was recorded on 11 December 2026 on a cluster of three control plane nodes (10.5.0.2 to 10.5.0.4) and one worker (10.5.0.5) running HeimdallOS v1.15.0-dev.7 and Kubernetes v1.37.1, with `talosctl` v1.15.0-dev.8.

## Preview a reset with a dry run

`--dry-run` prints the plan and stops. Use it every time before a real reset:

```console
$ talosctl -n 10.5.0.5 reset --dry-run
You are about to RESET (wipe) 1 node:
  node      10.5.0.5  (ops-worker-1, worker, version v1.15.0-dev.7)
  before    cordons and drains the Kubernetes node
  wipes     the whole system disk /dev/vda  (every partition: boot files, machine configuration and all data)
  after     the node shuts down and leaves the cluster; with no installed system left, it starts only from installation media or network boot
This cannot be undone.
Dry run: nothing was changed.
```

For each node, the plan says what happens before the wipe, what is wiped and what happens after it. By default a reset is graceful: the node is drained in Kubernetes and, on a control plane node, leaves etcd before anything is erased. It then wipes the whole system disk and shuts down. To keep the node in the cluster and erase only part of it, name the partitions with `--system-labels-to-wipe`, for example `EPHEMERAL` for the container images, pod data and etcd data; the node then reboots with its machine configuration. Add `--reboot` to reboot instead of shutting down.

## Quorum protection

etcd needs a majority of its members to accept changes. Resetting two of three control plane nodes would leave one member, and the cluster would stop. The dry run warns about it:

```console
$ talosctl -n 10.5.0.2,10.5.0.3 reset --dry-run
You are about to RESET (wipe) 2 nodes:
  node      10.5.0.2  (ops-controlplane-1, control plane, one of 3 etcd members, version v1.15.0-dev.7)
  before    cordons and drains the Kubernetes node, then removes its etcd member
  wipes     the whole system disk /dev/vda  (every partition: boot files, machine configuration and all data)
  after     the node shuts down and leaves the cluster; with no installed system left, it starts only from installation media or network boot
  node      10.5.0.3  (ops-controlplane-2, control plane, one of 3 etcd members, version v1.15.0-dev.7)
  ...
Warning: after this, etcd will have 1 of 3 members and loses quorum.
This cannot be undone.
Without --force-quorum-loss, talosctl refuses to do this: refusing to reset: etcd would keep 1 of 3 members, but it needs 2 to keep quorum, so the cluster would stop accepting changes
Dry run: nothing was changed.
```

The real command refuses, even with `--graceful=false`, which skips the drain and leaves the etcd member registered:

```console
$ talosctl -n 10.5.0.2,10.5.0.3 reset --graceful=false
You are about to RESET (wipe) 2 nodes:
  node      10.5.0.2  (ops-controlplane-1, control plane, one of 3 etcd members, version v1.15.0-dev.7)
  before    stops all pods without draining the Kubernetes node (--graceful=false); the etcd member stays registered, remove it afterwards with talosctl etcd remove-member
  ...
Warning: after this, etcd will have 1 of 3 members and loses quorum.
This cannot be undone.
refusing to reset: etcd would keep 1 of 3 members, but it needs 2 to keep quorum, so the cluster would stop accepting changes; nothing was changed. Pass --force-quorum-loss to go ahead anyway
```

To reset control plane nodes one after another, reset one, let the cluster settle, and replace it as shown in [Replace a failed control plane node](/docs/how-to/replace-control-plane-node/) before you reset the next. Pass `--force-quorum-loss` only when you mean to destroy the cluster data, as in the drill in [Back up etcd and restore it](/docs/how-to/back-up-and-restore-etcd/).

### When a control plane node does not answer

[Run report](/reports/2026-12-12-reset-quorum-down-member/) with the recorded scenario and checks that did not run.

etcd keeps a member in its list after the node behind it loses power or after a reset with `--graceful=false`. That member still counts towards the majority, although it no longer takes part in it. Before a reset, `talosctl` therefore asks every other etcd member for its status through the node it talks to, and counts a member that does not answer within four seconds as lost.

We recorded this on 12 December 2026 on a second cluster of three control plane nodes (10.7.0.2 to 10.7.0.4) and one worker running HeimdallOS v1.15.0-dev.8 and Kubernetes v1.37.1, with `talosctl` built from [HeimdallOS/heimdall#80](https://github.com/HeimdallOS/heimdall/pull/80). To simulate a power loss, we paused the virtual machine of `rq-controlplane-1`. Twenty seconds later etcd still listed all three members:

```console
$ sudo pkill -STOP -f '[q]emu-system.*rq-controlplane-1'
$ sleep 20
$ talosctl -n 10.7.0.3 etcd members
NODE       ID                 HOSTNAME            PEER URLS               CLIENT URLS             LEARNER
10.7.0.3   12edff1177863181   rq-controlplane-2   https://10.7.0.3:2380   https://10.7.0.3:2379   false
10.7.0.3   ab8c4cb3d6f590a7   rq-controlplane-3   https://10.7.0.4:2380   https://10.7.0.4:2379   false
10.7.0.3   ebfbe8a7f88d4bc5   rq-controlplane-1   https://10.7.0.2:2380   https://10.7.0.2:2379   false
```

A reset of one more control plane node now leaves a single working member, and `talosctl` refuses it, naming the member that does not answer:

```console
$ talosctl -n 10.7.0.3 reset --graceful=false
You are about to RESET (wipe) 1 node:

  node      10.7.0.3  (rq-controlplane-2, control plane, one of 3 etcd members, version v1.15.0-dev.8)
  before    stops all pods without draining the Kubernetes node (--graceful=false); the etcd member stays registered, remove it afterwards with talosctl etcd remove-member
  wipes     the whole system disk /dev/vda  (every partition: boot files, machine configuration and all data)
  after     the node shuts down and leaves the cluster; with no installed system left, it starts only from installation media or network boot

Warning: after this, etcd will have 1 of 3 members (rq-controlplane-1 already does not answer) and loses quorum.
This cannot be undone.
refusing to reset: etcd would keep 1 of 3 members (rq-controlplane-1 already does not answer), but it needs 2 to keep quorum, so the cluster would stop accepting changes; nothing was changed. Pass --force-quorum-loss to go ahead anyway
```

A graceful reset of the same node and a reset of the third node `rq-controlplane-3` were refused in the same way. Earlier versions counted only the registered members, saw three of them and allowed this reset, which stopped the cluster ([HeimdallOS/heimdall#76](https://github.com/HeimdallOS/heimdall/issues/76)). Bring the missing node back, or remove its member with `talosctl etcd remove-member` and add a replacement, before you reset another control plane node. A `Reset` object created with kubectl, as in [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/), is checked on the node by the same rules and refused with the same message.

![The paused control plane node and the refused resets, pauses shortened to three seconds](reset-member-down.gif)

Recording: [reset-member-down.cast](reset-member-down.cast).

## Confirm a reset

Without `--dry-run` and `--yes`, `talosctl` asks you to type the name of the node. For several nodes at once it asks for the text `reset N nodes`, with N the number of nodes, and any other answer cancels the command. Here we typed the wrong word first:

```console
$ talosctl -n 10.5.0.5 reset --reboot
You are about to RESET (wipe) 1 node:
  node      10.5.0.5  (ops-worker-1, worker, version v1.15.0-dev.7)
  before    cordons and drains the Kubernetes node
  wipes     the whole system disk /dev/vda  (every partition: boot files, machine configuration and all data)
  after     the node reboots and leaves the cluster; with no installed system left, it starts only from installation media or network boot
This cannot be undone.
Type the node name (ops-worker-1) to confirm: reboot
not confirmed: expected "ops-worker-1", got "reboot", so nothing was changed
$ talosctl -n 10.5.0.5 version --short
...
	NODE:        10.5.0.5
	Tag:         v1.15.0-dev.7
	...
```

The node kept running. With the right name, the reset went ahead:

```console
$ talosctl -n 10.5.0.5 reset --reboot
...
Type the node name (ops-worker-1) to confirm: ops-worker-1
watching nodes: [10.5.0.5]
    * 10.5.0.5: post check passed
```

In scripts and CI, where nobody can type, pass `--yes`. `talosctl` refuses to ask when standard input is not a terminal, so a script without `--yes` stops instead of erasing anything.

On a real machine, the node now waits for installation media or a network boot. Our test machines boot their kernel directly from the host and fetch their machine configuration over HTTP, so the worker installed itself again and rejoined the cluster under the same name:

```console
$ kubectl get nodes
NAME                 STATUS   ROLES           AGE     VERSION
ops-controlplane-1   Ready    control-plane   9m18s   v1.37.1
ops-controlplane-2   Ready    control-plane   9m24s   v1.37.1
ops-controlplane-3   Ready    control-plane   9m25s   v1.37.1
ops-worker-1         Ready    <none>          8m56s   v1.37.1
```

## Wipe a disk

`talosctl wipe disk` erases a disk that is not part of the system, for example a data disk before you hand the machine to another cluster. List the disks first and use the name the node reports:

```console
$ talosctl -n 10.5.0.5 get disks
NODE       NAMESPACE   TYPE   ID      VERSION   SIZE     READ ONLY   TRANSPORT   ROTATIONAL   WWID                                                          MODEL           SERIAL
10.5.0.5   runtime     Disk   loop0   2         91 MB    true
10.5.0.5   runtime     Disk   sda     2         2.1 GB   false       sata        true         t10.ATA     QEMU HARDDISK                           QM00001   QEMU HARDDISK   QM00001
10.5.0.5   runtime     Disk   vda     2         8.6 GB   false       virtio      true
$ talosctl -n 10.5.0.5 wipe disk sda --dry-run
You are about to WIPE 1 block device on 1 node:
  node      10.5.0.5
  target    sda  (wipe method FAST)
All data on the listed devices is lost. This cannot be undone.
Dry run: nothing was changed.
$ talosctl -n 10.5.0.5 wipe disk sda
You are about to WIPE 1 block device on 1 node:
  node      10.5.0.5
  target    sda  (wipe method FAST)
All data on the listed devices is lost. This cannot be undone.
Type the name of the block device (sda) to confirm: sda
```

The command prints nothing more when the wipe succeeds. The default `FAST` method erases only the file system and partition signatures; add `--method ZEROES` to overwrite the whole disk with zeroes, which takes much longer.

The dry run does not check that the device exists. In an earlier run we asked for `vdb`, the dry run accepted it, and the real command failed after the confirmation with `rpc error: code = NotFound desc = blockdevice "vdb" not found` ([HeimdallOS/heimdall#79](https://github.com/HeimdallOS/heimdall/issues/79)). Take the name from `talosctl get disks`.

![Dry runs, the quorum refusal, a wrong and a right confirmation, and a disk wipe, pauses shortened to three seconds](reset.gif)

Recording: [reset.cast](reset.cast).

## Undo

A reset or a wipe cannot be undone. To bring a reset node back, boot it from installation media or the network and apply its machine configuration, as for a new node. A control plane node then joins etcd as a new member; remove its old member first if the reset was not graceful.

## Troubleshooting

`refusing to reset: etcd would keep 1 of 3 members`
: The reset would break etcd quorum. Reset fewer control plane nodes at once, or add a replacement first.

`refusing to reset: etcd would keep 1 of 3 members (cp-1 already does not answer)`
: Another control plane node is already lost. Bring it back, or remove its etcd member and add a replacement, then reset.

`not confirmed: expected "...", got "..."`
: You typed something other than the requested text. Nothing was changed; run the command again.

`blockdevice "vdb" not found`
: The node has no disk by that name. Check the names with `talosctl get disks`.

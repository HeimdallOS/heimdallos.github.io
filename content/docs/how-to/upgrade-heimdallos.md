---
title: Upgrade HeimdallOS node by node and roll back
description: Upgrade the operating system of a running cluster one node at a time with kubectl or talosctl, without stopping the workload, and return a node to the previous version with talosctl rollback.
weight: 100
---
Upgrade HeimdallOS when a new version fixes a bug or a vulnerability that affects you, or when you need a feature it adds. The upgrade replaces the operating system of one node at a time. You ask for it with `kubectl`, by creating an `Upgrade` object of the node API, or with `talosctl upgrade`. In both cases the node installs the new version next to the running one, the node is drained, it reboots into the new version, and it is uncordoned once it is back. Kubernetes keeps running on the other nodes, and etcd keeps its quorum as long as you upgrade the control plane nodes one by one. If the new version misbehaves on a node, `talosctl rollback` returns that node to the version it ran before.

The `kubectl` steps were recorded on 21 December 2026 by the end-to-end test of HeimdallOS, as described in the next section. The `talosctl` steps were recorded on 11 December 2026 on a cluster of three control plane nodes and one worker, created as in [Create your first cluster](/docs/tutorials/first-cluster/) and running a small web service. The cluster ran HeimdallOS v1.15.0-dev.7, and we upgraded it to v1.15.0-dev.8. While we did it, a script on the host asked the web service for a page once a second through any node that answered. [Upgrades and rollback: what happens on the node](/docs/explanation/upgrades-and-rollback/) explains what each step does on the node.

Coming from Talos? A Talos node moves to HeimdallOS with the same `talosctl upgrade` and the HeimdallOS installer; [Move a cluster from Talos to HeimdallOS](/docs/how-to/move-from-talos/) covers the checks, the order of the nodes and the way back.

## Before you start

You need:

- For `kubectl`: a `kubeconfig` of a user with the `node.heimdallos.dev:admin` cluster role, and nodes that run a HeimdallOS version with the `Upgrade` resource. It ships in the first HeimdallOS release made after [HeimdallOS/heimdall#196](https://github.com/HeimdallOS/heimdall/pull/196) was merged; `kubectl api-resources --api-group=node.heimdallos.dev` lists `upgrades` when the nodes have it.
- For `talosctl`: `talosctl` of the version you are upgrading to, or newer, because a client that is older than the nodes may not know the API calls that the upgrade uses. You also need a `talosconfig` with the `os:admin` role for every node and a `kubeconfig` for the cluster, which `talosctl upgrade` uses to drain the node.
- The installer image of the new version. HeimdallOS publishes it as `ghcr.io/heimdallos/installer:<version>`, for example `ghcr.io/heimdallos/installer:v1.15.0-dev.8`.
- A healthy etcd cluster. Check it before you start: an upgrade takes one control plane node out of etcd for a minute or two, and a cluster that has already lost a member would lose its quorum.

If your workloads must stay available during the upgrade, run at least two replicas of each and give them a pod disruption budget, so the drain never evicts the last running copy. Our test service ran four replicas with a budget of one unavailable pod.

## Upgrade with kubectl

The end-to-end test of HeimdallOS upgrades its cluster with `kubectl` and records it. [Run 50926156569](https://github.com/HeimdallOS/heimdall/actions/runs/50926156569) of 21 December 2026 used a cluster of one control plane node and one worker in QEMU, running the test build v1.15.0-e2e.242, and upgraded it to v1.15.0-e2e.242-upgrade, an installer that differs from the running version only in its version string. The test served that installer from a registry on the test machine at `172.20.1.1:5005`; on your cluster, use the published image.

![kubectl upgrades the worker and then the control plane node, and kubectl get nodeinfos shows the new version on both, pauses shortened to three seconds](kubectl-upgrade.gif)

Recording: [kubectl-upgrade.cast](kubectl-upgrade.cast).

Check the version that every node runs:

```console
$ kubectl get nodeinfos
NAME                      NODE                      TYPE           VERSION           STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.242   running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.242   running   true
```

On a cluster with several control plane nodes, also check etcd as described in [Check the versions and etcd](#check-the-versions-and-etcd): `kubectl get etcdmembers` lists the members, and `talosctl etcd status` shows whether each of them answers.

Upgrade one node by creating an `Upgrade` object that names the node and the installer image:

```console
$ cat upgrade-worker.yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Upgrade
metadata:
  generateName: upgrade-
spec:
  nodeName: e2e-qemu-worker-1
  image: 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade

$ kubectl create -f upgrade-worker.yaml -o jsonpath='{.metadata.name} {.status.phase}: {.status.message}{"\n"}'
upgrade-k82xf Accepted: node e2e-qemu-worker-1 is installing 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade and will reboot into it
```

The node pulls the image before it answers, so `Accepted` means that the image is on the node and the upgrade has started. The node cordons and drains itself, installs the new version, reboots into it and uncordons itself when it is back; there is no client that has to stay connected. Watch `kubectl get nodeinfos` until the node reports the new version and `READY` is `true`, then go on with the next node:

```console
$ kubectl get nodeinfos
NAME                      NODE                      TYPE           VERSION                   STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.242           running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.242-upgrade   running   true
```

A control plane node is upgraded in the same way. While it reboots, its kube-apiserver and its etcd member stop. On a control plane node, the API refuses the upgrade when etcd would lose quorum for that time, counting members that already do not answer as lost; a single-member etcd, as in the test, is not refused, and `kubectl` gets no answer until the node is back. In the test, the control plane node was back with the new version a minute and a half after it accepted the request:

```console
$ kubectl create -f upgrade-controlplane.yaml -o jsonpath='{.metadata.name} {.status.phase}: {.status.message}{"\n"}'
upgrade-f8t5s Accepted: node e2e-qemu-controlplane-1 is installing 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade and will reboot into it

$ kubectl get nodeinfos
NAME                      NODE                      TYPE           VERSION                   STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.242-upgrade   running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.242-upgrade   running   true

$ kubectl get nodes
NAME                      STATUS   ROLES           AGE     VERSION
e2e-qemu-controlplane-1   Ready    control-plane   8m54s   v1.38.0-rc.1
e2e-qemu-worker-1         Ready    <none>          8m23s   v1.38.0-rc.1
```

[Upgrade a node](/docs/how-to/manage-nodes-with-kubectl/#upgrade-a-node) in Manage nodes with kubectl describes the dry run, the quorum rule and the other fields of the `Upgrade` object.

## Upgrade with talosctl

The rest of this page upgrades a cluster of three control plane nodes and one worker with `talosctl`, recorded on 11 December 2026. The order of the nodes and the checks between them are the same as with `kubectl`.

### Check the versions and etcd

Ask every node for its version, and one control plane node for the state of etcd:

```console
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4,10.5.0.5 version --short
Client:
HeimdallOS v1.15.0-dev.8
Server:
	NODE:        10.5.0.2
	Tag:         v1.15.0-dev.7
	SHA:         95f525cc
	...
	NODE:        10.5.0.5
	Tag:         v1.15.0-dev.7
	SHA:         95f525cc
	...
$ talosctl -n 10.5.0.2 etcd status
NODE       MEMBER             DB SIZE   IN USE            LEADER             RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS
10.5.0.2   c3d3020cf75b8728   2.4 MB    2.4 MB (99.83%)   c3d3020cf75b8728   1187         2           1187                 false     3.7.4      3.7.0
```

The member answers, it is not a learner, and the `ERRORS` column is empty. Pass all control plane nodes with `-n` to see every member at once, as in the next step; all of them should report the same leader and none of them an error. That is the state in which you can take one member away.

### Upgrade the control plane nodes one at a time

Upgrade the first control plane node:

```console
$ talosctl -n 10.5.0.2 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.2 upgrade image: ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.2: upgrade completed
ops-controlplane-1: node drained
WARNING: 10.5.0.2: server version 1.15.0-dev.7 is older than client version 1.15.0-dev.8
watching nodes: [10.5.0.2]
    * 10.5.0.2: post check passed
ops-controlplane-1: node uncordoned
```

The command returns when the node runs the new version and Kubernetes has marked it ready again. The lines above are what stays on the screen at the end; while the command runs, it redraws a progress line for each step. These are the steps as they appeared for our worker, shortened:

```text
downloading layer 24 MiB/109 MiB (22.0%)
layer pull complete
10.5.0.5: pulled image ghcr.io/heimdallos/installer@sha256:aaaff34324c123c76951054447a05599be65f73ed0222c05d7b6bb587f6fa3b5
10.5.0.5: 2026/12/11 12:51:30 running pre-flight checks
10.5.0.5: 2026/12/11 12:51:30 host Talos version: v1.15.0-dev.7
10.5.0.5: 2026/12/11 12:51:30 GRUB: default entry: "A", booted entry: "A"
10.5.0.5: 2026/12/11 12:51:30 copying from io reader to /boot/B/vmlinuz
10.5.0.5: 2026/12/11 12:51:30 copying from io reader to /boot/B/initramfs.xz
10.5.0.5: 2026/12/11 12:51:30 writing /boot/grub/grub.cfg to disk
10.5.0.5: 2026/12/11 12:51:30 installation of v1.15.0-dev.8 complete
10.5.0.5: upgrade completed
ops-worker-1: cordoning node
ops-worker-1: draining node
ops-worker-1: evicting pod default/web-9b6cbf98f-9jh7p
ops-worker-1: evicted pod default/web-9b6cbf98f-9jh7p
ops-worker-1: node drained
* 10.5.0.5: unavailable, retrying...
* 10.5.0.5: post check passed
ops-worker-1: waiting for node to become Ready
ops-worker-1: node uncordoned
```

The node pulls the installer image, and the installer writes the new kernel and initramfs into the second boot slot (`B`, because the node booted from `A`) and makes it the default boot entry. Then `talosctl` drains the node, the node reboots, and `talosctl` waits until the node answers again and Kubernetes reports it ready before it uncordons it. The warning about the older server version is printed because the node still runs the old version at that moment; it does not mean that anything failed.

Before you upgrade the next control plane node, check the version of the upgraded one and the state of etcd:

```console
$ talosctl -n 10.5.0.2 version --short
...
	NODE:        10.5.0.2
	Tag:         v1.15.0-dev.8
	SHA:         11b437f8
...
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 etcd status
NODE       MEMBER             DB SIZE   IN USE             LEADER             RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS
10.5.0.3   a11f04921160740d   3.4 MB    3.4 MB (100.00%)   a11f04921160740d   1631         3           1631                 false     3.7.4      3.7.0
10.5.0.4   3f514b04a96a7532   3.4 MB    3.4 MB (99.88%)    a11f04921160740d   1631         3           1631                 false     3.7.4      3.7.0
10.5.0.2   c3d3020cf75b8728   3.4 MB    3.4 MB (99.76%)    a11f04921160740d   1631         3           1631                 false     3.7.4      3.7.0
```

The upgraded node is back in etcd as a full member. Repeat the upgrade and the two checks for `10.5.0.3` and then for `10.5.0.4`. In our run, the etcd leader moved from one member to another as the nodes rebooted, and the raft term went up from 2 to 5; both are normal during a rolling restart.

`talosctl upgrade` refuses to start on a control plane node when etcd is not healthy. Do not override that with `--force` unless you have a recent [etcd snapshot](/docs/how-to/back-up-and-restore-etcd/) and you accept that the cluster may stop accepting writes.

### Upgrade the workers

Upgrade the workers in the same way. You can pass several workers in one command; `talosctl` drains and reboots them in parallel, so pass only as many as your workloads can lose at once.

```console
$ talosctl -n 10.5.0.5 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.5 upgrade image: ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.5: upgrade completed
ops-worker-1: node drained
WARNING: 10.5.0.5: server version 1.15.0-dev.7 is older than client version 1.15.0-dev.8
watching nodes: [10.5.0.5]
    * 10.5.0.5: post check passed
ops-worker-1: node uncordoned
```

![Upgrading three control plane nodes and a worker, played at the recorded speed with pauses shortened to three seconds](upgrade.gif)

Recording: [upgrade.cast](upgrade.cast).

### Check the result

Kubernetes reports the operating system of each node in the `OS-IMAGE` column:

```console
$ kubectl get nodes -o wide
NAME                 STATUS   ROLES           AGE     VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION        CONTAINER-RUNTIME
ops-controlplane-1   Ready    control-plane   5m31s   v1.37.1   10.5.0.2      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
ops-controlplane-2   Ready    control-plane   5m25s   v1.37.1   10.5.0.3      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
ops-controlplane-3   Ready    control-plane   5m4s    v1.37.1   10.5.0.4      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
ops-worker-1         Ready    <none>          5m12s   v1.37.1   10.5.0.5      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
```

All four nodes run v1.15.0-dev.8. The Kubernetes version is still v1.37.1, because an upgrade of HeimdallOS does not change it; [Upgrade Kubernetes](/docs/how-to/upgrade-kubernetes/) covers that step.

The upgrade of all four nodes took four minutes, from 12:47:54 to 12:51:47 by the clock of the probe script. In that time the script asked for a page 223 times, and every request got an answer:

```console
$ ~/day2/probe-summary.sh
attempts: 223, answered: 223, failed: 0
```

## Roll back a node

If a node misbehaves on the new version, return it to the previous one with `talosctl rollback`. The node API has no rollback yet, so this step needs `talosctl` even after an upgrade with `kubectl`. The previous version is still on the disk of the node, in the other of the two boot slots, so the rollback does not download anything; [Upgrades and rollback: what happens on the node](/docs/explanation/upgrades-and-rollback/) explains how this works.

We rolled back the worker of a second cluster, which we first upgraded from v1.15.0-dev.7 to v1.15.0-dev.8. Wait until the upgraded node answers before you roll it back: `talosctl upgrade` returns as soon as the node has rebooted, and for a few more seconds the node refuses connections.

```console
$ talosctl -n 10.5.0.5 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.5 upgrade image: ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.5: upgrade completed
ops-worker-1: node drained
WARNING: 10.5.0.5: server version 1.15.0-dev.7 is older than client version 1.15.0-dev.8
watching nodes: [10.5.0.5]
    * 10.5.0.5: post check passed
ops-worker-1: node uncordoned
$ until talosctl -n 10.5.0.5 version --short >/dev/null 2>&1; do sleep 5; done; kubectl wait --for=condition=Ready node/ops-worker-1 --timeout=5m
node/ops-worker-1 condition met
$ talosctl -n 10.5.0.5 version --short
...
Server:
	NODE:        10.5.0.5
	Tag:         v1.15.0-dev.8
	SHA:         11b437f8
	...
$ talosctl -n 10.5.0.5 rollback
```

`talosctl rollback` prints nothing when it succeeds. The node reboots at once, and unlike `upgrade` it does not drain the Kubernetes node first, so drain it yourself with `kubectl drain` if the pods on it must move in an orderly way. Wait until the node is back and check the version:

```console
$ until talosctl -n 10.5.0.5 version --short >/dev/null 2>&1; do sleep 5; done; kubectl wait --for=condition=Ready node/ops-worker-1 --timeout=5m
node/ops-worker-1 condition met
$ talosctl -n 10.5.0.5 version --short
...
Server:
	NODE:        10.5.0.5
	Tag:         v1.15.0-dev.7
	SHA:         95f525cc
	...
$ kubectl get node ops-worker-1 -o wide
NAME           STATUS   ROLES    AGE     VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION        CONTAINER-RUNTIME
ops-worker-1   Ready    <none>   2m11s   v1.37.1   10.5.0.5      <none>        HeimdallOS (v1.15.0-dev.7)   7.3.8-talos (amd64)   containerd://2.3.8
```

The node runs v1.15.0-dev.7 again. To move it forward later, run the same `talosctl upgrade` command; in our run the second upgrade went through like the first and the node reported v1.15.0-dev.8 again.

A rollback returns only the operating system. The machine configuration and the data on the node stay as they are, and only one previous version is kept, so two rollbacks in a row do not go back two versions.

![Upgrading the worker, rolling it back and upgrading it again, pauses shortened to three seconds](rollback.gif)

Recording: [rollback.cast](rollback.cast).

## Troubleshooting

`connection refused` right after an upgrade
: In our run, the first `talosctl` commands that we sent to the worker immediately after `talosctl upgrade` returned failed with `dial tcp 10.5.0.5:50000: connect: connection refused`, although the upgrade had reported `post check passed`. The node was still finishing its boot. A command sent half a minute later worked. If you script upgrades, wait until `talosctl version` answers before the next step.

`error: reboot sequence completed` in the progress output
: While the node reboots, the progress line shows `* 10.5.0.5: error: reboot sequence completed` and then `unavailable, retrying...`. Both lines are part of a normal reboot: the connection to the node closes when the old version stops. The upgrade failed only if the command exits with an error.

The upgrade refuses to start because etcd is unhealthy
: Run `talosctl -n <control plane nodes> etcd status` and fix the member that reports an error or does not answer before you upgrade. [Replace a failed control plane node](/docs/how-to/replace-control-plane-node/) shows how to remove a member that is gone for good.

The drain does not finish
: A pod disruption budget that allows no evictions, or a single-replica workload with a budget, blocks the drain until `--drain-timeout` expires. Scale the workload up, or pass `--drain=false` if you accept that its pods stop when the node reboots.

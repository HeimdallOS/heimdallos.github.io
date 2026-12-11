---
title: Back up etcd and restore it after losing every control plane node
description: Take an etcd snapshot with talosctl, and bring a cluster back from that snapshot after the etcd data on all control plane nodes is gone.
weight: 120
---
etcd holds the whole state of Kubernetes: every object, secret and lease. As long as a majority of the etcd members are alive, the cluster survives the loss of a node, and [Replace a failed control plane node](/docs/how-to/replace-control-plane-node/) shows how to replace one. If a majority is lost, for example because the disks of all control plane nodes fail or someone wipes them, the cluster stops. The only way back is a snapshot of etcd taken earlier, so take snapshots regularly and keep them away from the cluster.

This page shows how to take a snapshot and how to restore from it. We ran a real disaster drill: we wiped the etcd data on all three control plane nodes of a working cluster and restored it from a snapshot. The cluster had three control plane nodes (10.5.0.2 to 10.5.0.4) and one worker (10.5.0.5), ran HeimdallOS v1.15.0-dev.7 and Kubernetes v1.37.1, and served a small web service with four replicas. Everything was recorded on 11 December 2026.

## Before you start

You need `talosctl` with a `talosconfig` and `kubectl`. To take snapshots, a `talosconfig` with the `os:etcd:backup` role is enough; [Rotate certificates](/docs/how-to/rotate-certificates/) shows how to issue one for a backup job. To restore, you need the `os:admin` role and the machine configuration of the control plane nodes. The restore does not need anything else from the old cluster: the certificates and keys come from the machine configuration, and the Kubernetes objects come from the snapshot.

## Take a snapshot

We wrote a marker object before the snapshot and another one after it, so that we can see later what the restore brought back:

```console
$ kubectl create configmap drill-before --from-literal=written=before-the-snapshot
configmap/drill-before created
$ talosctl -n 10.5.0.2 etcd snapshot etcd.snapshot
etcd snapshot saved to "etcd.snapshot" (14610464 bytes)
snapshot info: hash 74bbe481, revision 2942, total keys 742, total size 14610432
$ ls -lh etcd.snapshot
-rw------- 1 runner runner 14M Dec 11 14:08 etcd.snapshot
$ kubectl create configmap drill-after --from-literal=written=after-the-snapshot
configmap/drill-after created
```

`talosctl etcd snapshot` asks one control plane node to stream a consistent copy of its etcd database to your machine, and any healthy member can do it. The command prints a hash and the revision, which help you match a file to the time it was taken.

The snapshot contains every object of the cluster, Secrets included, so store it as carefully as the machine configuration. Run the command on a schedule, for example from a CronJob or a timer on a machine outside the cluster, and keep several copies.

## The disaster

We wiped the `EPHEMERAL` volume, which holds the etcd data, on all three control plane nodes at once. `talosctl reset` refuses to do this, because it would destroy the cluster data:

```console
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 reset --graceful=false --reboot --system-labels-to-wipe EPHEMERAL --yes
You are about to RESET (wipe) 3 nodes:
  node      10.5.0.2  (ops-controlplane-1, control plane, one of 3 etcd members, version v1.15.0-dev.8)
  ...
Warning: after this, no etcd member is left. The cluster loses all its data.
This cannot be undone.
refusing to reset: the reset removes every etcd member (ops-controlplane-3, ops-controlplane-2, ops-controlplane-1), which destroys the cluster data while other nodes may still belong to the cluster; ...
```

For the drill we passed `--force-quorum-loss`, the flag that tells `talosctl` we mean it. [Reset and wipe a node safely](/docs/how-to/reset-and-wipe/) explains this protection.

```console
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 reset --graceful=false --reboot --system-labels-to-wipe EPHEMERAL --yes --force-quorum-loss
...
watching nodes: [10.5.0.2 10.5.0.3 10.5.0.4]
    * 10.5.0.2: post check passed
    * 10.5.0.3: post check passed
    * 10.5.0.4: post check passed
```

The nodes rebooted with their machine configuration but without etcd data. The Kubernetes API stopped answering, and each control plane node reported in its kernel log that etcd waits for a bootstrap:

```console
$ talosctl -n 10.5.0.2 dmesg | grep "etcd is waiting to join" | tail -n 1
10.5.0.2: user: warning: [2026-12-11T14:09:49.346874388Z]: [talos] etcd is waiting to join the cluster, if this node is the first node in the cluster, please run `talosctl bootstrap` against one of the following IPs ...
$ talosctl -n 10.5.0.2 service etcd
service "etcd" is not registered on any nodes
$ kubectl get nodes --request-timeout=5s
context deadline exceeded - error from a previous attempt: EOF
```

## Restore from the snapshot

Run `talosctl bootstrap` with `--recover-from` against one control plane node. The command uploads the snapshot, checks its hash, and starts a new single-member etcd cluster from it on that node. The other control plane nodes then join it as new members, because their machine configuration says they belong to the same cluster.

```console
$ talosctl -n 10.5.0.2 bootstrap --recover-from=./etcd.snapshot
recovering from snapshot "./etcd.snapshot": hash 74bbe481, revision 2942, total keys 742, total size 14610432
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 etcd status
NODE       MEMBER             DB SIZE   IN USE           LEADER             RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS
10.5.0.3   fe703c67761fa0ba   15 MB     11 MB (77.43%)   8ae57205e43e2ac2   399          2           399                  false     3.7.4      3.7.0
10.5.0.4   a456f81d5078bccd   15 MB     11 MB (77.52%)   8ae57205e43e2ac2   399          2           399                  false     3.7.4      3.7.0
10.5.0.2   8ae57205e43e2ac2   15 MB     11 MB (77.49%)   8ae57205e43e2ac2   399          2           399                  false     3.7.4      3.7.0
```

All three members are back with new member IDs, and their database holds the 14 MB of the snapshot.

Bootstrap only one node, because running `bootstrap` on a second node would start a second, separate etcd cluster.

## Check the result

```console
$ kubectl get configmap drill-before drill-after
NAME           DATA   AGE
drill-before   1      3m
Error from server (NotFound): configmaps "drill-after" not found
```

The object written before the snapshot is back, and the one written after it is gone: the cluster returned to the moment of the snapshot. Anything created or changed after that moment is lost, which is why the interval between snapshots decides how much you can lose.

The nodes and the workload come back on their own. The web pods on the control plane nodes were restarted when their nodes were wiped, so the deployment took a little while to become available again:

```console
$ kubectl wait --for=condition=Ready nodes --all --timeout=10m
node/ops-controlplane-1 condition met
node/ops-controlplane-2 condition met
node/ops-controlplane-3 condition met
node/ops-worker-1 condition met
$ kubectl rollout status deployment/web --timeout=10m
Waiting for deployment "web" rollout to finish: 0 of 4 updated replicas are available...
...
deployment "web" successfully rolled out
$ kubectl get pods -o wide
NAME                  READY   STATUS    RESTARTS   AGE   IP           NODE                 NOMINATED NODE   READINESS GATES
web-9b6cbf98f-bxfkx   1/1     Running   1          13m   10.244.2.2   ops-controlplane-1   <none>           <none>
web-9b6cbf98f-g86bs   1/1     Running   1          13m   10.244.1.3   ops-controlplane-2   <none>           <none>
web-9b6cbf98f-kvwj7   1/1     Running   1          12m   10.244.1.2   ops-controlplane-2   <none>           <none>
web-9b6cbf98f-lj8sq   1/1     Running   1          13m   10.244.0.2   ops-controlplane-3   <none>           <none>
$ ~/day2/probe-summary.sh
attempts: 153, answered: 2, failed: 151 (first failure 14:08:18, last 14:11:25)
```

The web service did not answer for about three minutes, from the wipe until the pods ran again. In this test cluster all four replicas ran on control plane nodes, so the wipe took all of them down; on a cluster whose workloads run on workers, the pods keep running while the control plane is gone, but nothing in Kubernetes can change until the restore.

![The disaster drill: wiping etcd on all control plane nodes and restoring it from the snapshot, pauses shortened to three seconds](disaster.gif)

Recordings: [backup.cast](backup.cast) for the snapshot and [disaster.cast](disaster.cast) for the drill.

## Troubleshooting

`refusing to reset: the reset removes every etcd member`
: This is the protection described in [Reset and wipe a node safely](/docs/how-to/reset-and-wipe/). Pass `--force-quorum-loss` only in a drill or when you really mean to destroy the cluster data.

`talosctl service etcd` says `service "etcd" is not registered on any nodes`
: After the wipe, a control plane node does not start the etcd service until the cluster is bootstrapped. The node is waiting, not broken; look for `etcd is waiting to join the cluster` in `talosctl dmesg` and run the bootstrap.

`bootstrap` fails with a hash mismatch
: The file is incomplete or was changed. A snapshot from `talosctl etcd snapshot` always has a hash. If you copied the database file `member/snap/db` from a node instead, add `--recover-skip-hash-check`.

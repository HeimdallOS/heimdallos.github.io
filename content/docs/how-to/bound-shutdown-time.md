---
title: Limit how long a reboot can take
description: Set the shutdown timeout so that a reboot, a shutdown or an upgrade finishes even when an NFS server, a Ceph cluster or the Kubernetes API stops answering, and read which step the node was stuck in.
weight: 155
verified: v1.15.0-nfs.11, 2026-12-16
---
Before a node reboots, shuts down or upgrades, it stops its pods and system services and unmounts its volumes. Some of these steps wait for things outside the node. When a pod writes to an NFS volume and the NFS server stops answering, the process that writes is stuck in the kernel, and nothing on the node can make it finish. On HeimdallOS v1.15.0-heimdall.2 such a node never completes the reboot: in our test it was still on its old boot after 20 minutes and came back only when the NFS server answered again.

The `ShutdownConfig` document limits the whole stop to a timeout, 10 minutes by default. When the timeout passes, the node writes to its log the phase and the task it is stuck in, tries to flush its disks for at most 30 seconds, and reboots or powers off without finishing the remaining steps. In the same test, a node with this setting came back 10 minutes and 47 seconds after the reboot request with the default timeout, and after 3 minutes and 46 seconds with a timeout of 3 minutes.

The setting comes with [pull request #31](https://github.com/HeimdallOS/heimdall/pull/31). HeimdallOS v1.15.0-heimdall.2 and earlier releases do not have it. Everything below was recorded on 16 December 2026 on QEMU clusters of one control plane node and one worker, running the HeimdallOS build v1.15.0-nfs.11 made from that pull request; each test had a cluster of its own. You need `talosctl` and a `talosconfig` with the `os:admin` role to change the configuration.

## Set the timeout

Write the document to a file and apply it to the node as a patch. The node takes the new value without a reboot, and the next reboot, shutdown or upgrade uses it:

```console
$ cat shutdown.yaml
apiVersion: v1alpha1
kind: ShutdownConfig
timeout: 3m
$ talosctl -n 10.5.41.3 patch machineconfig --mode=no-reboot --patch @shutdown.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.41.3
Applied configuration without a reboot
```

The timeout accepts values from 3 minutes to 24 hours; without the document the node uses 10 minutes. The [`ShutdownConfig` reference](/docs/reference/configuration/runtime/shutdownconfig/) describes the field.

The timeout bounds everything the node does before it goes down:

- a reboot and a shutdown, from the request to the moment the node reboots or powers off;
- an upgrade, up to the moment the node starts writing the new version to its disk. If the timeout passes before that, the node reboots into the version it runs now. Writing the new version is never interrupted;
- draining the node and, during a graceful reset, leaving etcd. Each of these gets a fifth of the timeout, 2 minutes by default. When the Kubernetes API does not answer within 10 seconds, the node skips the drain and logs a warning.

`talosctl reboot --mode force` skips all of these steps, as before, so it has nothing to limit.

## What the node logs while it stops

The node writes the following lines to its kernel log and its console. We copied them from the console of the worker, whose pod was writing to an NFS server that we had blocked with a firewall rule before the reboot. When the reboot starts, the node says how long it may take:

```text
[talos] reboot sequence: 16 phase(s)
[talos] shutdown deadline: the reboot sequence has 10m0s to stop the node, until 16:35:46; after that the node reboots without finishing it
```

Every 30 seconds it reports how long it has been stopping and which phase and task are running. On this node, stopping the pods took 3 minutes and 20 seconds, because the container runtime could not stop the container that was waiting for the NFS server. The node then started to stop its system services and stayed in that phase:

```text
[talos] shutdown deadline: stopping for 3m0s of 10m0s: phase "cleanup" for 3m0s, task "stopAllPods" for 3m0s
[talos] task stopAllPods (1/1): failed to stop and remove pods: failed stopping pod default/writer: StopContainer "4e406f94..." from runtime service failed: rpc error: code = DeadlineExceeded desc = stream terminated by RST_STREAM with error code: CANCEL
[talos] task stopAllPods (1/1): done, 3m20.552043652s
[talos] phase stopServices (7/16): 1 tasks(s)
[talos] service[sandboxd](Stopping): Sending SIGKILL to sandboxd
[talos] shutdown deadline: stopping for 3m30s of 10m0s: phase "stopServices" for 9s, task "stopServicesForUpgrade" for 9s
...
[talos] shutdown deadline: stopping for 9m30s of 10m0s: phase "stopServices" for 6m9s, task "stopServicesForUpgrade" for 6m9s
```

`sandboxd` is the process that holds the namespaces in which the container runtime, kubelet and all pods run. It cannot exit while a process inside it waits for the NFS server, so the phase never ends on its own. This is where v1.15.0-heimdall.2 stays until the server comes back. When the timeout passes, the node names the step it was stuck in, gives up on flushing the disks after 30 seconds, and reboots:

```text
[talos] shutdown deadline: the reboot sequence did not stop the node within 10m0s; still running: phase "stopServices" for 6m39s, task "stopServicesForUpgrade" for 6m39s; the node reboots now without finishing the sequence
[talos] shutdown deadline: syncing the filesystems did not finish within 30s, a filesystem does not respond; going on without it
```

Data that the pod had not yet written to the NFS server is lost, as it would be after a power cut. Data on the local disks of the node is flushed when the flush completes in time.

![Reboot of a worker with an unreachable NFS server and the default timeout of 10 minutes, pauses shortened to three seconds](reboot-default-timeout.gif)

Recording: [reboot-default-timeout.cast](reboot-default-timeout.cast).

## How long the reboot took in our tests

Each test created a new cluster, started a pod on the worker that writes 64 MiB files to a hard NFSv3 mount, blocked the NFS server once data was being written, and rebooted the worker. The table shows the time from the reboot request to the moment the worker answered with a new boot ID:

| Version | Timeout | Worker back after | Where the node was when it went down |
|---|---|---|---|
| v1.15.0-heimdall.2 | none | not back after 20 minutes; back 36 seconds after we unblocked the NFS server | phase `stopServices`, `Sending SIGKILL to sandboxd` |
| v1.15.0-nfs.11 | 10m (default) | 10m47s | phase `stopServices`, task `stopServicesForUpgrade`, for 6m39s |
| v1.15.0-nfs.11 | 3m | 3m46s | phase `cleanup`, task `stopAllPods`, for 3m0s |

With the timeout of 3 minutes, the node went down while it was still stopping the pods:

![Setting a timeout of 3 minutes and rebooting the worker with an unreachable NFS server, pauses shortened to three seconds](reboot-3m-timeout.gif)

Recording: [reboot-3m-timeout.cast](reboot-3m-timeout.cast). The run on v1.15.0-heimdall.2 is in [reboot-heimdall2.cast](reboot-heimdall2.cast).

## Choose a timeout

The default of 10 minutes leaves a healthy node enough time for a slow drain, because the drain gets a fifth of the timeout, and it still brings back a node whose storage hangs. A shorter timeout brings such a node back sooner, but it also shortens the drain: with 3 minutes, pods that need more than 36 seconds to leave the node are stopped without finishing the drain. A longer timeout suits nodes whose drain waits for PodDisruptionBudgets on large stateful workloads.

## How this is tested

The release workflow of HeimdallOS runs the same test, `hack/heimdall/reboot-hung-nfs.sh`, on every release candidate with a timeout of 3 minutes and publishes nothing unless the worker is back within the timeout plus five minutes. The [`reboot-hung-nfs` workflow](https://github.com/HeimdallOS/heimdall/blob/main/.github/workflows/heimdall-reboot-hung-nfs.yaml) runs it on demand against a published release or a branch. The runs on this page are [49843651713](https://github.com/HeimdallOS/heimdall/actions/runs/49843651713) for the build and [49821649761](https://github.com/HeimdallOS/heimdall/actions/runs/49821649761) for v1.15.0-heimdall.2; their logs and recordings are kept as artifacts.

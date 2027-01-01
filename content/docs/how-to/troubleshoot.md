---
title: Troubleshoot a node or a cluster
description: Find out why a HeimdallOS node or cluster misbehaves with the health check, service status and logs, the kernel log and events, and collect a support bundle for a bug report.
weight: 160
---
A HeimdallOS node has no shell and no SSH, so you cannot log in and look around. Everything you would look at on another Linux machine is available through the API instead: the state and logs of every service, the kernel log, the event stream of the node, its configuration and the resources that describe its network and disks. This page shows the commands we use first, on three failures that we caused on purpose: a kubelet that does not start, a control plane node that stops answering, and a network whose DNS server goes down. At the end it shows how to collect everything into a support bundle for a bug report.

Everything below was recorded on 11 December 2026 on a cluster of three control plane nodes (10.5.0.2 to 10.5.0.4) and one worker (10.5.0.5) running HeimdallOS v1.15.0-dev.7 and Kubernetes v1.37.1. You need `talosctl` with a `talosconfig` and `kubectl`; reading logs and state needs at least the `os:reader` role, changing the configuration needs `os:admin`.

## Start with the health check

`talosctl health` checks the cluster from the bottom up: etcd, the HeimdallOS API on every node, the kubelets, the boot sequence, the control plane pods, and the Kubernetes nodes, kube-proxy and CoreDNS. It waits until each check passes or the timeout runs out, so the first check that does not pass points to the layer to look at.

```console
$ talosctl -n 10.5.0.2 health --wait-timeout 2m
discovered nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.4" "10.5.0.5"]
waiting for etcd to be healthy: ...
waiting for etcd to be healthy: OK
waiting for etcd members to be consistent across nodes: ...
waiting for etcd members to be consistent across nodes: OK
...
waiting for coredns to report ready: OK
waiting for all k8s nodes to report schedulable: ...
waiting for all k8s nodes to report schedulable: OK
```

Run it against a control plane node. It finds the other nodes through Kubernetes; if Kubernetes does not answer, list the nodes yourself with `--control-plane-nodes` and `--worker-nodes`.

## Look at one node

`talosctl services` lists the services of a node with their state and the result of the last health check. `talosctl dmesg` prints the kernel log, which on HeimdallOS also contains the log of `machined`, the process that runs the node. `talosctl events` prints the event stream of the node: boot phases, service changes and the readiness of the machine.

```console
$ talosctl -n 10.5.0.5 services
NODE       SERVICE      STATE     HEALTH   LAST CHANGE   LAST EVENT
10.5.0.5   apid         Running   OK       5s ago        Health check successful
10.5.0.5   auditd       Running   OK       14s ago       Health check successful
10.5.0.5   containerd   Running   OK       14s ago       Health check successful
10.5.0.5   cri          Running   OK       12s ago       Health check successful
10.5.0.5   dashboard    Running   ?        13s ago       Process Process(["/sbin/dashboard"]) started with PID 339
10.5.0.5   kubelet      Running   OK       6s ago        Health check successful
10.5.0.5   machined     Running   OK       14s ago       Health check successful
10.5.0.5   sandboxd     Running   OK       12s ago       Health check successful
10.5.0.5   syslogd      Running   OK       14s ago       Health check successful
10.5.0.5   udevd        Running   OK       13s ago       Health check successful
$ talosctl -n 10.5.0.5 dmesg | tail -n 5
10.5.0.5: user: warning: [2026-12-11T13:59:58.510580052Z]: [talos] boot sequence: done: 7.640398496s
10.5.0.5: user: warning: [2026-12-11T14:00:01.238402152Z]: [talos] machine is running and ready {"component": "controller-runtime", "controller": "runtime.MachineStatusController"}
10.5.0.5: user: warning: [2026-12-11T14:00:01.241568672Z]: [talos] removing fallback entry {"component": "controller-runtime", "controller": "runtime.DropUpgradeFallbackController"}
10.5.0.5: user: warning: [2026-12-11T14:00:01.241783822Z]: [talos] META: saving to /dev/vda4
10.5.0.5: user: warning: [2026-12-11T14:00:01.256930032Z]: [talos] META: saved 1 keys
$ timeout 5 talosctl -n 10.5.0.5 events --tail 5 || true
NODE       ID                     EVENT   ACTOR   SOURCE   MESSAGE
10.5.0.5   dce03ni5fjec739irlcg   talos/runtime/machine.TaskEvent
           startAllServices       STOP
10.5.0.5   dce03ni5fjec739irld0   talos/runtime/machine.PhaseEvent
           startEverything        STOP
10.5.0.5   dce03ni5fjec739irldg   talos/runtime/machine.SequenceEvent
           boot                   STOP
10.5.0.5   dce03ni5fjec739irle0   talos/runtime/machine.MachineStatusEvent
           RUNNING                ready: false, unmet conditions: [nodeReady]
10.5.0.5   dce03oa5fjec739irleg   talos/runtime/machine.MachineStatusEvent
           RUNNING                ready: true, unmet conditions: []
```

`talosctl events` keeps watching after it prints the last events, so stop it with Ctrl+C, or with `timeout` as above. The last event shows whether the node considers itself ready and, if not, which conditions are not met. A few minutes earlier this node had been upgraded, rolled back and upgraded again, which is why the kernel log mentions the fallback boot entry.

## Failure 1: the kubelet does not start

We gave the kubelet of the worker a flag that does not exist. On current machine configurations the kubelet settings live in a separate `KubeletConfig` document, so the patch is that document:

```console
$ cat kubelet-bad.yaml
apiVersion: v1alpha1
kind: KubeletConfig
extraArgs:
  no-such-flag: "true"
$ talosctl -n 10.5.0.5 patch machineconfig --mode=no-reboot --patch @kubelet-bad.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ kubectl get nodes
NAME                 STATUS     ROLES           AGE     VERSION
ops-controlplane-1   Ready      control-plane   3m53s   v1.37.1
ops-controlplane-2   Ready      control-plane   3m56s   v1.37.1
ops-controlplane-3   Ready      control-plane   3m57s   v1.37.1
ops-worker-1         NotReady   <none>          3m39s   v1.37.1
```

A minute later the worker was `NotReady`. Kubernetes cannot tell you why, because the kubelet is the component that reports to it. Ask the node:

```console
$ talosctl -n 10.5.0.5 service kubelet
NODE                  10.5.0.5
ID                    kubelet
STATE                 Waiting
HEALTH                Fail
LAST HEALTH MESSAGE   service not running
EVENTS                [Waiting]: Error running Containerd(kubelet), going to restart forever: task "kubelet" failed: exit code 1 (last log "E1211 14:01:06.590398    1334 run.go:72] \"command failed\" err=\"failed to parse kubelet flag: unknown flag: --no-such-flag\"") (3s ago)
                      [Running]: Started task kubelet (PID 1912) for container kubelet (3s ago)
                      ...
$ talosctl -n 10.5.0.5 logs kubelet --tail 5
10.5.0.5: E1211 14:00:45.703659    1014 run.go:72] "command failed" err="failed to parse kubelet flag: unknown flag: --no-such-flag"
10.5.0.5: E1211 14:00:50.935948    1092 run.go:72] "command failed" err="failed to parse kubelet flag: unknown flag: --no-such-flag"
...
```

The service restarts the kubelet every few seconds and shows the last line of its log in the event, which here already names the cause. `talosctl logs` prints the full log of any service, and `talosctl logs -k` the logs of Kubernetes containers that run on the node outside of the kubelet's control.

To remove the flag, patch the same document with `$patch: delete` on the key. A bare JSON patch (`[{"op": "remove", ...}]`) does not work here: a configuration has several documents, and a JSON patch has to [name the one it changes](/docs/how-to/patch-and-apply/#change-one-document-with-a-json-patch).

```console
$ cat kubelet-fix.yaml
apiVersion: v1alpha1
kind: KubeletConfig
extraArgs:
  no-such-flag:
    $patch: delete
$ talosctl -n 10.5.0.5 patch machineconfig --mode=no-reboot --patch @kubelet-fix.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ kubectl wait --for=condition=Ready node/ops-worker-1 --timeout=5m
node/ops-worker-1 condition met
```

If a patch is rejected, `talosctl patch` still prints `patched ...` before the error ([HeimdallOS/heimdall#60](https://github.com/HeimdallOS/heimdall/issues/60)). Read the lines after it: an `rpc error: code = InvalidArgument` means the node kept its old configuration.

## Failure 2: a control plane node stops answering

We froze the virtual machine of the third control plane node, as a hung host or a network partition would. etcd keeps working with two members out of three, but the commands that need all members show which one is missing:

```console
$ timeout 30 talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 etcd status
NODE       MEMBER             DB SIZE   IN USE             LEADER             RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS
10.5.0.3   849ae2b6f3ef11ee   4.3 MB    4.3 MB (100.00%)   c3d3020cf75b8728   2187         2           2187                 false     3.7.4      3.7.0
10.5.0.2   c3d3020cf75b8728   4.3 MB    4.3 MB (100.00%)   c3d3020cf75b8728   2187         2           2187                 false     3.7.4      3.7.0
error from node 10.5.0.4: rpc error: code = Canceled desc = context canceled
$ talosctl -n 10.5.0.2 health --wait-timeout 1m
discovered nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.4" "10.5.0.5"]
waiting for etcd to be healthy: ...
waiting for etcd to be healthy: error getting etcd membership status from node "10.5.0.4": rpc error: code = Unavailable desc = connection error: desc = "transport: Error while dialing: dial tcp 10.5.0.4:50000: connect: no route to host"
rpc error: code = DeadlineExceeded desc = context deadline exceeded
```

A node that does not answer at all makes `talosctl` wait, which is why we wrap the call in `timeout`. The two members that answer still agree on a leader, so the cluster keeps working. Once we let the virtual machine run again, the health check passed after the node had caught up:

```console
$ talosctl -n 10.5.0.2 health --wait-timeout 5m
...
waiting for etcd to be healthy: error getting etcd membership status from node "10.5.0.4": ...
waiting for etcd to be healthy: OK
...
waiting for all k8s nodes to report ready: some nodes are not ready: [ops-controlplane-3]
waiting for all k8s nodes to report ready: OK
...
waiting for all k8s nodes to report schedulable: OK
```

If the node does not come back, replace it as shown in [Replace a failed control plane node](/docs/how-to/replace-control-plane-node/). If two of three control plane nodes are gone, etcd has lost its majority; see [Back up etcd and restore it](/docs/how-to/back-up-and-restore-etcd/).

## Failure 3: the DNS server of the network stops

The nodes of our test network use the host at 10.5.0.1 as their DNS server. We stopped it and started a pod with an image that was not on the worker yet:

```console
$ talosctl -n 10.5.0.5 get resolvers
NODE       NAMESPACE   TYPE             ID          VERSION   RESOLVERS                                                    SEARCH DOMAINS
10.5.0.5   network     ResolverStatus   resolvers   2         ["10.5.0.1","2606:4700:4700::1111","2001:4860:4860::8888"]   []
$ kubectl run dns-test --image=quay.io/prometheus/busybox:latest --restart=Never --overrides '{"spec":{"nodeName":"ops-worker-1"}}' -- sleep 3600
pod/dns-test created
$ kubectl get pod dns-test
NAME       READY   STATUS         RESTARTS   AGE
dns-test   0/1     ErrImagePull   0          60s
$ kubectl describe pod dns-test | tail -n 6
  ...
  Warning  Failed   15s (x3 over 59s)  kubelet  spec.containers{dns-test}: Failed to pull image "quay.io/prometheus/busybox:latest": failed to pull and unpack image "quay.io/prometheus/busybox:latest": failed to resolve reference "quay.io/prometheus/busybox:latest": failed to do request: Head "https://quay.io/v2/prometheus/busybox/manifests/latest": dial tcp: lookup quay.io on 127.0.0.53:53: server misbehaving
  ...
```

`get resolvers` shows the DNS servers the node uses, whether they came from DHCP, from the machine configuration or from the defaults. The pull error names 127.0.0.53, which is not the real DNS server but the caching resolver that runs on every HeimdallOS node. Its log shows what happened to the request upstream:

```console
$ talosctl -n 10.5.0.5 logs dns-resolve-cache --tail 20 | grep -iE "error|fail|timeout" | tail -n 3
...
10.5.0.5: 2026-12-11T14:04:12.037Z WARN dns request to upstream failed {"component": "dns-resolve-cache", "question": "quay.io.", "upstream": "[2001:4860:4860::8888]:53", "error": "dial udp [2001:4860:4860::8888]:53: connect: network is unreachable"}
10.5.0.5: 2026-12-11T14:04:12.037Z WARN error serving dns request {"component": "dns-resolve-cache", "error": "dial udp [2001:4860:4860::8888]:53: connect: network is unreachable"}
```

The first server did not answer, and the fallback servers are IPv6 addresses that this network cannot reach. When we started the DNS server again, the kubelet pulled the image on its next attempt, without any change on the node:

```console
$ kubectl wait --for=condition=Ready pod/dns-test --timeout=5m
pod/dns-test condition met
$ kubectl get pod dns-test
NAME       READY   STATUS    RESTARTS   AGE
dns-test   1/1     Running   0          99s
```

For other network problems, the same approach works with other resources: `talosctl get addresses`, `get routes`, `get links` and `get timeservers` show what the node has configured, and `talosctl netstat` shows its open connections.

## Collect a support bundle

When you report a bug, attach a support bundle. `talosctl support` collects the logs of all services, the kernel log, the state of all resources, the processes, the mounts and the Kubernetes objects of the system pods from every node you name, and writes them into one zip file:

```console
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4,10.5.0.5 support --no-encryption -O support.zip
  21s [==================] 100% cluster: collect udevd.state
Support bundle is written to support.zip
$ ls -lh support.zip
-rw-r--r-- 1 runner runner 1.3M Dec 11 14:06 support.zip
$ unzip -l support.zip | head -n 25
Archive:  support.zip
  Length      Date    Time    Name
---------  ---------- -----   ----
    31347  1980-00-00 00:00   kubernetesResources/nodes.yaml
   254237  1980-00-00 00:00   kubernetesResources/systemPods.yaml
   106587  1980-00-00 00:00   10.5.0.2/dmesg.log
   176153  1980-00-00 00:00   10.5.0.2/controller-runtime.log
   ...
$ unzip -l support.zip | tail -n 3
      378  1980-00-00 00:00   10.5.0.5/service-logs/udevd.state
---------                     -------
 14866402                     733 files
```

Pass `--no-encryption`. Without it, the current `talosctl` encrypts the bundle to a built-in list of keys that belong to Sidero Labs employees, so neither you nor the HeimdallOS maintainers can open it ([HeimdallOS/heimdall#59](https://github.com/HeimdallOS/heimdall/issues/59)). To encrypt the bundle for a specific person, use `--encryption-no-default-recipients --encryption-recipients <their age or SSH public key>`.

The bundle contains host names, addresses, logs and the names of your workloads. Look through it before you attach it to a public issue.

![The health check, the three failures and the support bundle, pauses shortened to three seconds](troubleshoot.gif)

Recording: [troubleshoot.cast](troubleshoot.cast).

## Errors we hit while writing this page

`kubelet config is already set in v1alpha1 config (.machine.kubelet)`
: The patch set `.machine.kubelet` in the old `v1alpha1` document, while the configuration already has a `KubeletConfig` document. Patch the document instead, as shown above. The same applies to `.machine.network.nameservers` (use a `ResolverConfig` document) and to the settings of etcd and the Kubernetes components.

`JSON6902 patches are not supported for multi-document machine configuration`
: Use a strategic merge patch with `$patch: delete` to remove a key, or [name the document](/docs/how-to/patch-and-apply/#change-one-document-with-a-json-patch) in the JSON patch.

`WithTailDuration can't be specified at the same time with WithTailEvents or WithTailID`
: `talosctl events` accepts either `--tail` or `--duration`, not both.

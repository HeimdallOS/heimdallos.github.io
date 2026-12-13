---
title: Replace a failed control plane node
description: Remove a dead control plane node from etcd and Kubernetes and join a new machine in its place, without stopping the cluster.
weight: 130
---
A cluster with three control plane nodes keeps working when one of them dies, because etcd still has two of its three members and therefore a majority. It cannot survive a second failure in that state, so replace the dead node soon. Replacing it takes three steps: remove the dead member from etcd, remove the node from Kubernetes, and give a new machine the control plane configuration of the cluster. The new machine then joins etcd as a new member.

We recorded this on 11 December 2026 on a cluster of three control plane nodes (10.5.0.2 to 10.5.0.4) and one worker (10.5.0.5) running HeimdallOS v1.15.0-dev.7 and Kubernetes v1.37.1. A small web service ran during the replacement, and a script on the host asked it for a page once a second. We killed the virtual machine of the third control plane node to simulate a power failure, and brought up an empty machine at 10.5.0.6 as its replacement.

## Before you start

You need `talosctl` with an `os:admin` `talosconfig` and `kubectl`. Make sure that the other control plane nodes are healthy before you change anything: if a second member is in trouble, removing the dead one does not help, and you may need [Back up etcd and restore it](/docs/how-to/back-up-and-restore-etcd/) instead. Take a snapshot of etcd first in any case.

The new machine must boot HeimdallOS from installation media or network boot and wait in maintenance mode, where it accepts a machine configuration over the API without authentication.

## Find the dead member

```console
$ timeout 20 talosctl -n 10.5.0.4 version --short
Client:
HeimdallOS v1.15.0-dev.8
Server:
error getting version from node 10.5.0.4: rpc error: code = Unavailable desc = connection error: desc = "transport: Error while dialing: dial tcp 10.5.0.4:50000: connect: no route to host"
$ talosctl -n 10.5.0.2 etcd members
NODE       ID                 HOSTNAME             PEER URLS               CLIENT URLS             LEARNER
10.5.0.2   8ae57205e43e2ac2   ops-controlplane-1   https://10.5.0.2:2380   https://10.5.0.2:2379   false
10.5.0.2   a456f81d5078bccd   ops-controlplane-3   https://10.5.0.4:2380   https://10.5.0.4:2379   false
10.5.0.2   fe703c67761fa0ba   ops-controlplane-2   https://10.5.0.3:2380   https://10.5.0.3:2379   false
$ timeout 30 talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 etcd status
NODE       MEMBER             DB SIZE   IN USE           LEADER             RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS
10.5.0.3   fe703c67761fa0ba   15 MB     12 MB (81.78%)   8ae57205e43e2ac2   755          2           755                  false     3.7.4      3.7.0
10.5.0.2   8ae57205e43e2ac2   15 MB     12 MB (81.86%)   8ae57205e43e2ac2   755          2           755                  false     3.7.4      3.7.0
error from node 10.5.0.4: rpc error: code = Unavailable desc = connection error: desc = "transport: Error while dialing: dial tcp 10.5.0.4:50000: connect: no route to host"
$ kubectl get nodes
NAME                 STATUS     ROLES           AGE   VERSION
ops-controlplane-1   Ready      control-plane   15m   v1.37.1
ops-controlplane-2   Ready      control-plane   15m   v1.37.1
ops-controlplane-3   NotReady   control-plane   15m   v1.37.1
ops-worker-1         Ready      <none>          14m   v1.37.1
```

etcd still lists the dead node as a member, because a member stays until someone removes it. The two live members agree on a leader. Note the ID of the dead member, `a456f81d5078bccd`.

## Remove the dead node

Remove the member from etcd through a live control plane node, then delete the Kubernetes node object:

```console
$ talosctl -n 10.5.0.2 etcd remove-member a456f81d5078bccd
$ talosctl -n 10.5.0.2 etcd members
NODE       ID                 HOSTNAME             PEER URLS               CLIENT URLS             LEARNER
10.5.0.2   8ae57205e43e2ac2   ops-controlplane-1   https://10.5.0.2:2380   https://10.5.0.2:2379   false
10.5.0.2   fe703c67761fa0ba   ops-controlplane-2   https://10.5.0.3:2380   https://10.5.0.3:2379   false
$ kubectl delete node ops-controlplane-3
node "ops-controlplane-3" deleted
```

etcd now has two members, and two out of two is still a majority. Remove the dead member before you add the new one. If you add a fourth member while the dead one is still listed, etcd needs three of four members for a majority, and one more failure stops the cluster.

If the old machine might come back, for example after a repair, wipe its disk before you start it again. Otherwise it boots with its old configuration and tries to rejoin etcd as the member that you removed.

## Join a new machine

The new machine is in maintenance mode, so `talosctl` talks to it with `--insecure`:

```console
$ talosctl -n 10.5.0.6 get disks --insecure
NODE       NAMESPACE   TYPE   ID      VERSION   SIZE     READ ONLY   TRANSPORT   ROTATIONAL   WWID   MODEL   SERIAL
10.5.0.6   runtime     Disk   loop0   2         91 MB    true
10.5.0.6   runtime     Disk   vda     2         8.6 GB   false       virtio      true
```

It needs the control plane configuration of the cluster. Take it from a healthy control plane node rather than from the `controlplane.yaml` you generated when you created the cluster: the node's configuration includes every change made since then, such as a newer Kubernetes version after `upgrade-k8s` and new CAs after `rotate-ca`. A new node with an outdated file would try to join with the old certificates and fail.

```console
$ talosctl -n 10.5.0.3 get machineconfig v1alpha1 -o jsonpath='{.spec}' > controlplane.yaml
$ grep -nE "^ *image:" controlplane.yaml
24:    image: ghcr.io/heimdallos/installer:v1.15.0-dev.7
79:image: ghcr.io/siderolabs/kubelet:v1.37.1
262:image: registry.k8s.io/kube-apiserver:v1.37.1
266:image: registry.k8s.io/kube-controller-manager:v1.37.1
272:image: registry.k8s.io/kube-scheduler:v1.37.1
279:image: registry.k8s.io/kube-proxy:v1.37.1
```

The file holds the secrets of the cluster, so keep it as safe as your `talosconfig` and delete it when you are done. Check the install disk and any settings that are specific to one machine, such as a static address or a host name; in our cluster all control plane nodes get their address over DHCP and share the same configuration. Then apply it:

```console
$ talosctl apply-config --insecure -n 10.5.0.6 --file controlplane.yaml
Applied configuration without a reboot
```

The machine installs HeimdallOS to its disk with the installer image from the configuration, reboots into it, and joins the cluster. etcd first adds it as a learner, a member that receives data but does not vote, and promotes it to a full member once it has caught up:

```console
$ talosctl -n 10.5.0.6 version --short
...
Server:
	NODE:        10.5.0.6
	Tag:         v1.15.0-dev.7
	SHA:         95f525cc
	...
$ talosctl -n 10.5.0.2 etcd members
NODE       ID                 HOSTNAME             PEER URLS               CLIENT URLS             LEARNER
10.5.0.2   860c78fe630c7d89   ops-controlplane-4   https://10.5.0.6:2380   https://10.5.0.6:2379   false
10.5.0.2   8ae57205e43e2ac2   ops-controlplane-1   https://10.5.0.2:2380   https://10.5.0.2:2379   false
10.5.0.2   fe703c67761fa0ba   ops-controlplane-2   https://10.5.0.3:2380   https://10.5.0.3:2379   false
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.6 etcd status
NODE       MEMBER             DB SIZE   IN USE           LEADER             RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS
10.5.0.3   fe703c67761fa0ba   15 MB     13 MB (87.50%)   8ae57205e43e2ac2   1146         2           1146                 false     3.7.4      3.7.0
10.5.0.2   8ae57205e43e2ac2   15 MB     13 MB (87.58%)   8ae57205e43e2ac2   1146         2           1146                 false     3.7.4      3.7.0
10.5.0.6   860c78fe630c7d89   15 MB     13 MB (87.52%)   8ae57205e43e2ac2   1146         2           1146                 false     3.7.4      3.7.0
```

![Removing the dead control plane node and joining a new machine, pauses shortened to three seconds](replace.gif)

Recording: [replace.cast](replace.cast).

## Check the result

```console
$ kubectl get nodes -o wide
NAME                 STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION        CONTAINER-RUNTIME
ops-controlplane-1   Ready    control-plane   16m   v1.37.1   10.5.0.2      <none>        HeimdallOS (v1.15.0-dev.7)   7.3.8-talos (amd64)   containerd://2.3.8
ops-controlplane-2   Ready    control-plane   16m   v1.37.1   10.5.0.3      <none>        HeimdallOS (v1.15.0-dev.7)   7.3.8-talos (amd64)   containerd://2.3.8
ops-controlplane-4   Ready    control-plane   25s   v1.37.1   10.5.0.6      <none>        HeimdallOS (v1.15.0-dev.7)   7.3.8-talos (amd64)   containerd://2.3.8
ops-worker-1         Ready    <none>          16m   v1.37.1   10.5.0.5      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
```

The endpoints in your `talosconfig` still name the old address, so replace them, and run the health check with the new list of nodes:

```console
$ talosctl config endpoint 10.5.0.2 10.5.0.3 10.5.0.6
$ talosctl -n 10.5.0.2 health --control-plane-nodes 10.5.0.2,10.5.0.3,10.5.0.6 --worker-nodes 10.5.0.5 --wait-timeout 10m
discovered nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.6" "10.5.0.5"]
waiting for etcd to be healthy: ...
waiting for etcd to be healthy: OK
...
waiting for all control plane static pods to be running: missing static pods on node 10.5.0.6: [kube-system/kube-apiserver kube-system/kube-controller-manager kube-system/kube-scheduler]
waiting for all control plane static pods to be running: OK
waiting for all control plane components to be ready: ...
waiting for all control plane components to be ready: some pods are not ready for kube-apiserver: [kube-apiserver-ops-controlplane-4]
waiting for all control plane components to be ready: OK
...
waiting for all k8s nodes to report schedulable: OK
$ ~/day2/probe-summary.sh
attempts: 135, answered: 135, failed: 0
```

The web service answered every request while the control plane node was dead and while it was replaced. If your Kubernetes API endpoint is a load balancer or a DNS name that lists the control plane addresses, replace the old address there too.

## Troubleshooting

The new node stays at `etcd is waiting to join the cluster`
: It cannot reach the other members, or its certificates do not match theirs. The second happens when the configuration came from an old file and the cluster CAs were rotated since; take the configuration from a running control plane node as shown above.

`etcd remove-member` fails with a quorum error
: More than one member is unavailable. Do not remove members in that state; bring one of them back first, or restore from a snapshot.

The new node joins, but the old one is still listed by `kubectl get nodes`
: Delete the node object with `kubectl delete node`; HeimdallOS does not delete it, because a `NotReady` node may come back.

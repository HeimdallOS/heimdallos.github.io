---
title: Manage nodes with kubectl
description: Read node state and service logs, reboot and reset HeimdallOS nodes with kubectl, with Kubernetes RBAC deciding who may do what and the Kubernetes audit log recording it.
weight: 20
verified: v1.15.0-e2e.81, 2026-12-11
---
Every HeimdallOS node serves the API group `node.heimdallos.dev`, and the cluster's kube-apiserver serves it next to its own resources through the API Aggregation Layer. You manage nodes with the `kubectl` and kubeconfig you already have: `kubectl get nodeinfos` shows every node, `kubectl get links` shows network interfaces, and creating a `Reboot` or a `Reset` object reboots or resets a node. Kubernetes RBAC decides who may read node state and who may reboot or reset a node, and the Kubernetes audit log records every request.

Before this API, node operations went through `talosctl` alone, with client certificates of their own that Kubernetes RBAC did not cover and whose use did not appear in the Kubernetes audit log. Giving someone access to node logs meant giving them a `talosconfig`, and taking it back meant rotating certificates. With the node API, granting access is a `ClusterRoleBinding` and taking it back is deleting the binding. `talosctl` keeps working as before, and the plan in [design 0001](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0001-kubectl-node-api.md) is to turn it into a thin alias that sends each command to this API and prints the `kubectl` command that does the same.

Everything on this page was recorded on 11 December 2026 by the end-to-end test of HeimdallOS, on a cluster of one control plane node and one worker in QEMU, running the test build v1.15.0-e2e.81 and Kubernetes v1.38.0-rc.1, with `kubectl` v1.38.0. The node API ships in the first HeimdallOS release made after it was merged in [HeimdallOS/heimdall#48](https://github.com/HeimdallOS/heimdall/pull/48).

![kubectl reads node state and a service log, and resets are refused without confirmation, when they would destroy etcd, and for a user without the right role](kubectl-nodes.gif)

Recording: [kubectl-nodes.cast](kubectl-nodes.cast).

## Before you start

You need a HeimdallOS cluster and a kubeconfig of a cluster administrator. Nothing has to be installed or enabled: the control plane nodes register the API group, a Service that points each kube-apiserver to the node API on its own node, and three cluster roles. Check that `kubectl` sees the group:

```console
$ kubectl api-resources --api-group=node.heimdallos.dev --sort-by=name -o name
acquireconfigspecs.node.heimdallos.dev
acquireconfigstatuses.node.heimdallos.dev
addressspecs.node.heimdallos.dev
addressstatuses.node.heimdallos.dev
...
zswapstatuses.node.heimdallos.dev
```

The test cluster listed 182 resource types. Most of them are generated from the resources that the node keeps about itself, such as network links, addresses, routes, disks and volumes, so a new kind of node state appears in `kubectl` without a change to the API. Resources that hold secrets, such as certificates and keys, are left out. A few resources are written by hand: `nodeinfos`, `nodeservices` and `etcdmembers` for reading, and `reboots` and `resets` for actions.

## Read the state of the nodes

All resources of the group are cluster-scoped. An object's name starts with the name of its node, and the label `node.heimdallos.dev/name` carries the node name, so a label selector limits a list to one node. A list without a selector shows every node in the cluster: the control plane asks every node and merges the answers.

```console
$ kubectl get nodeinfos
NAME                      NODE                      TYPE           VERSION          STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.81   running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.81   running   true
```

`nodeservices` lists the system services of a node and their health:

```console
$ kubectl get nodeservices -l node.heimdallos.dev/name=e2e-qemu-worker-1
NAME                           NODE                SERVICE      STATE     HEALTH
e2e-qemu-worker-1.apid         e2e-qemu-worker-1   apid         Running   healthy
e2e-qemu-worker-1.auditd       e2e-qemu-worker-1   auditd       Running   healthy
e2e-qemu-worker-1.containerd   e2e-qemu-worker-1   containerd   Running   healthy
e2e-qemu-worker-1.cri          e2e-qemu-worker-1   cri          Running   healthy
e2e-qemu-worker-1.dashboard    e2e-qemu-worker-1   dashboard    Running   unknown
e2e-qemu-worker-1.kubelet      e2e-qemu-worker-1   kubelet      Running   healthy
e2e-qemu-worker-1.machined     e2e-qemu-worker-1   machined     Running   healthy
e2e-qemu-worker-1.nodeapi      e2e-qemu-worker-1   nodeapi      Running   healthy
e2e-qemu-worker-1.sandboxd     e2e-qemu-worker-1   sandboxd     Running   healthy
e2e-qemu-worker-1.syslogd      e2e-qemu-worker-1   syslogd      Running   healthy
e2e-qemu-worker-1.udevd        e2e-qemu-worker-1   udevd        Running   healthy
```

`nodeapi` in this list is the service that serves the API on port 50003 of every node.

Network interfaces, addresses and routes come from the same resources that the node uses to configure its network:

```console
$ kubectl get links -l node.heimdallos.dev/name=e2e-qemu-worker-1
NAME                          NODE                ID          ALIAS   TYPE       KIND     HW ADDR                                           OPER STATE   LINK STATE
e2e-qemu-worker-1.bond0       e2e-qemu-worker-1   bond0               ether      bond     0a:ec:d4:39:6a:9b                                 down         false
e2e-qemu-worker-1.cni0        e2e-qemu-worker-1   cni0                ether      bridge   0a:8e:03:13:cb:a3                                 down         false
e2e-qemu-worker-1.dummy0      e2e-qemu-worker-1   dummy0              ether      dummy    5a:0c:6c:99:e0:46                                 down         false
e2e-qemu-worker-1.enp0s7      e2e-qemu-worker-1   enp0s7      net0    ether               ba:65:19:f1:9f:22                                 up           true
e2e-qemu-worker-1.flannel.1   e2e-qemu-worker-1   flannel.1           ether      vxlan    ca:2e:ca:9d:f0:99                                 unknown      true
e2e-qemu-worker-1.ip6tnl0     e2e-qemu-worker-1   ip6tnl0             tunnel6    ip6tnl   00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00   down         false
e2e-qemu-worker-1.lo          e2e-qemu-worker-1   lo                  loopback            00:00:00:00:00:00                                 unknown      true
e2e-qemu-worker-1.sit0        e2e-qemu-worker-1   sit0                sit        sit      00:00:00:00                                       down         false
e2e-qemu-worker-1.teql0       e2e-qemu-worker-1   teql0               void                                                                  down         false
e2e-qemu-worker-1.tunl0       e2e-qemu-worker-1   tunl0               ipip       ipip     00:00:00:00                                       down         false
```

`kubectl get addresses` and `kubectl get routes` work the same way. Disks and etcd members:

```console
$ kubectl get disks
NAME                            NODE                      ID      SIZE    READ ONLY   TRANSPORT   ROTATIONAL   WWID   MODEL   SERIAL
e2e-qemu-controlplane-1.loop0   e2e-qemu-controlplane-1   loop0   90 MB   true
e2e-qemu-controlplane-1.vda     e2e-qemu-controlplane-1   vda     16 GB   false       virtio      true
e2e-qemu-worker-1.loop0         e2e-qemu-worker-1         loop0   90 MB   true
e2e-qemu-worker-1.vda           e2e-qemu-worker-1         vda     16 GB   false       virtio      true

$ kubectl get etcdmembers
NAME                      NODE                      ID                 HOSTNAME                  LEARNER
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   fbaa0a4502da6d56   e2e-qemu-controlplane-1   false
```

Add `-o yaml` to any of these commands to see the full object.

## Read the log of a service

A node service has a `log` subresource. `kubectl` has no command for custom subresources, so read it with `kubectl get --raw`; `tailLines` limits the output to the last lines, and `follow=true` keeps the stream open:

```console
$ kubectl get --raw /apis/node.heimdallos.dev/v1alpha1/nodeservices/e2e-qemu-worker-1.kubelet/log?tailLines=3
{"ts":1797002126609.6184,"caller":"pkg/remote_runtime.go:666","msg":"ContainerStatus from runtime service failed",...}
{"ts":1797002126609.6423,"caller":"kubelet/pod_container_deletor.go:56","msg":"DeleteContainer returned error",...}
{"ts":1797002127454.5994,"caller":"kubelet/kubelet_volumes.go:161","msg":"Cleaned up orphaned pod volumes dir",...}
```

The lines are cut on this page; the recording shows them in full.

## Reboot a node

An action is an object that you create. Save the request as `reboot.yaml`:

```yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Reboot
metadata:
  generateName: reboot-
spec:
  nodeName: e2e-qemu-worker-1
```

Create it:

```console
$ kubectl create -f reboot.yaml -o jsonpath='{.metadata.name} {.status.phase}{"\n"}'
reboot-lrh6h Accepted
```

`Accepted` means that the node started the reboot. The node goes through the same reboot sequence as for `talosctl reboot`. In the test, the worker came back with a new boot ID and reported itself ready again:

```console
$ kubectl get nodeinfo e2e-qemu-worker-1
NAME                NODE                TYPE     VERSION          STAGE     READY
e2e-qemu-worker-1   e2e-qemu-worker-1   worker   v1.15.0-e2e.81   running   true
```

## Reset a node

A reset wipes a node, so the API asks you to confirm it and refuses resets that would destroy the cluster. A `Reset` that only names the node is refused:

```console
$ cat reset.yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Reset
metadata:
  name: reset-e2e-qemu-worker-1
spec:
  nodeName: e2e-qemu-worker-1

$ kubectl create -f reset.yaml
The Reset "reset-e2e-qemu-worker-1" is invalid: spec.confirmNodeName: Required value: must be "e2e-qemu-worker-1", the hostname of the node: the reset wipes that node, so name it to confirm
```

`spec.confirmNodeName` must repeat the hostname of the node. A misspelled field name is an error as well, because the API refuses unknown fields. Before you reset for real, run the request as a server-side dry run: the node checks it and returns the plan without changing anything.

```console
$ cat reset-confirmed.yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Reset
metadata:
  name: reset-e2e-qemu-worker-1
spec:
  nodeName: e2e-qemu-worker-1
  confirmNodeName: e2e-qemu-worker-1

$ kubectl create -f reset-confirmed.yaml --dry-run=server -o yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Reset
metadata:
  creationTimestamp: "2026-12-11T15:16:12Z"
  labels:
    node.heimdallos.dev/name: e2e-qemu-worker-1
  name: reset-e2e-qemu-worker-1
spec:
  confirmNodeName: e2e-qemu-worker-1
  nodeName: e2e-qemu-worker-1
status:
  message: node e2e-qemu-worker-1 would be reset
  phase: DryRun
  summary: |
    You are about to RESET (wipe) 1 node:

      node      e2e-qemu-worker-1  (e2e-qemu-worker-1, worker, version v1.15.0-e2e.81)
      before    cordons and drains the Kubernetes node
      wipes     the whole system disk /dev/vda  (every partition: boot files, machine configuration and all data)
      after     the node shuts down and leaves the cluster; with no installed system left, it starts only from installation media or network boot

    This cannot be undone.
  wipes: 'the whole system disk /dev/vda (every partition: boot files, machine configuration
    and all data)'
```

The summary is the same plan that `talosctl reset --dry-run` prints, described in [Reset and wipe a node safely](/docs/how-to/reset-and-wipe/). The spec takes the same options: `graceful` (true when not set), `reboot`, `mode` (`all`, `system-disk` or `user-disks`), `systemLabelsToWipe` to wipe only some volumes of the system disk, and `userDisksToWipe`. Run the same `kubectl create -f reset-confirmed.yaml` without `--dry-run` to reset the node.

The API also applies the quorum rules of `talosctl reset`. The test cluster has one control plane node, so resetting it removes the only etcd member and destroys the cluster data. Even with the confirmation, the request is refused:

```console
$ kubectl create -f reset-controlplane.yaml --dry-run=server
The Reset "reset-e2e-qemu-controlplane-1" is invalid: spec.allowQuorumLoss: Forbidden: refusing to reset: the reset removes every etcd member (e2e-qemu-controlplane-1), which destroys the cluster data while other nodes may still belong to the cluster; set spec.allowQuorumLoss to true to reset node e2e-qemu-controlplane-1 anyway
```

Set `spec.allowQuorumLoss: true` only when you mean to destroy the cluster, for example before you take every machine out of service.

## Give access with Kubernetes RBAC

The control plane registers three cluster roles: `node.heimdallos.dev:reader` reads every resource of the group and service logs, `node.heimdallos.dev:operator` can also reboot nodes, and `node.heimdallos.dev:admin` can also reset them. Bind them like any other cluster role. In the test, a service account got the reader role:

```console
$ kubectl create serviceaccount -n default node-reader
serviceaccount/node-reader created

$ kubectl create clusterrolebinding e2e-node-reader --clusterrole=node.heimdallos.dev:reader --serviceaccount=default:node-reader
clusterrolebinding.rbac.authorization.k8s.io/e2e-node-reader created

$ kubectl get nodeinfos --as=system:serviceaccount:default:node-reader
NAME                      NODE                      TYPE           VERSION          STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.81   running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.81   running   true

$ kubectl auth can-i create resets.node.heimdallos.dev --as=system:serviceaccount:default:node-reader
Warning: resource 'resets' is not namespace scoped in group 'node.heimdallos.dev'

no

$ kubectl create -f reset-confirmed.yaml --as=system:serviceaccount:default:node-reader
Error from server (Forbidden): error when creating "reset-confirmed.yaml": resets.node.heimdallos.dev is forbidden: User "system:serviceaccount:default:node-reader" cannot create resource "resets" in API group "node.heimdallos.dev" at the cluster scope
```

kube-apiserver checks RBAC before it passes a request on, and the node API checks it again with a `SubjectAccessReview`, so a client that reaches port 50003 directly with a token is held to the same rules. When a control plane passes a request on to another node, it sends only the node API role that the request needs, and that node checks the role and the reset rules itself.

## Find the requests in the audit log

kube-apiserver records requests to the node API in its audit log like any other request. The refused reset above appears with the user who sent it, the user it impersonated and the reason it was refused. The test read the log with `talosctl` on the control plane node:

```console
$ talosctl read /var/log/audit/kube/kube-apiserver.log | grep resets | tail -1
{"kind":"Event","apiVersion":"audit.k8s.io/v1","level":"Metadata","auditID":"87f217db-24a1-41e0-b9f2-95da9e64fdd1","stage":"ResponseComplete","requestURI":"/apis/node.heimdallos.dev/v1alpha1/resets?fieldManager=kubectl-create&fieldValidation=Strict","verb":"create","user":{"username":"admin","groups":["system:masters","system:authenticated"],"extra":{"authentication.kubernetes.io/credential-id":["X509SHA256=d331fcc99a35e1de2fc193370452fe46bab6132cd9f51a591ea28cca3a76ebdb"]}},"impersonatedUser":{"username":"system:serviceaccount:default:node-reader","groups":["system:serviceaccounts","system:serviceaccounts:default","system:authenticated"]},"authenticationMetadata":{"impersonationConstraint":"impersonate:serviceaccount"},"sourceIPs":["172.20.1.1"],"userAgent":"kubectl/v1.38.0 (linux/amd64) kubernetes/7fedc97","objectRef":{"resource":"resets","apiGroup":"node.heimdallos.dev","apiVersion":"v1alpha1"},"responseStatus":{"metadata":{},"status":"Failure","message":"resets.node.heimdallos.dev is forbidden: User \"system:serviceaccount:default:node-reader\" cannot create resource \"resets\" in API group \"node.heimdallos.dev\" at the cluster scope","reason":"Forbidden","details":{"group":"node.heimdallos.dev","kind":"resets"},"code":403},"requestReceivedTimestamp":"2026-12-11T15:16:22.849036Z","stageTimestamp":"2026-12-11T15:16:22.850361Z","annotations":{"authorization.k8s.io/decision":"forbid","authorization.k8s.io/reason":""}}
```

## Limits of v1alpha1

The first version serves `get`, `list` and `create` and has two limits. It does not support `watch`, so `kubectl get -w` and controllers that watch these resources are refused. Reboots and resets are not stored after the node accepts them: `kubectl create` returns the object with its status, and `kubectl get reboots` and `kubectl get resets` are refused, because there is nothing to read. To follow an action, watch the node with `kubectl get nodeinfo` or `kubectl get node`.

## Undo

A reboot or a reset cannot be undone through the API. To take access away, delete the binding, and the service account if you created one for the purpose:

```bash
kubectl delete clusterrolebinding e2e-node-reader
kubectl delete serviceaccount -n default node-reader
```

## Troubleshooting

If `kubectl` does not know a resource type of the group, check that the API group is registered and available with `kubectl get apiservice v1alpha1.node.heimdallos.dev`. The control plane nodes register it once Kubernetes is up and keep it registered; nodes that still run Talos during a [move from Talos](/docs/how-to/move-from-talos/) do not serve the group, so manage them with `talosctl` until every node runs HeimdallOS.

If a list shows some nodes and not others, the control plane could not reach the missing nodes on port 50003 at the internal IP address of their Kubernetes `Node` object. Check that the address is right and that a firewall between the nodes lets the port through.

If a reset is refused with a message about `confirmNodeName` or `allowQuorumLoss`, the node applied a safety rule, and the message says which value it expects. A refusal that says `is forbidden` comes from Kubernetes RBAC: bind a role that allows the action.

## Frequently asked questions

**Do I still need talosctl?** Not to read node state and service logs, or to reboot and reset nodes. `talosctl` and the gRPC node API keep working unchanged, so tools built on them, such as the Terraform provider and Cluster API providers, are not affected. Other tasks, such as changing the machine configuration and upgrading, are planned for later versions of the API.

**Who can reset a node?** Only users whom Kubernetes RBAC allows to create `resets.node.heimdallos.dev`, for example through the `node.heimdallos.dev:admin` cluster role, and only with the node's hostname as confirmation.

**Does the API work before the cluster exists?** Not in this version: the control plane registers the API group once Kubernetes runs, so you create the cluster and manage its nodes before that point with `talosctl`.

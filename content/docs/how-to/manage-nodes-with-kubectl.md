---
title: Manage nodes with kubectl
description: Read node state and service logs, reboot, reset and upgrade HeimdallOS nodes with kubectl, with Kubernetes RBAC deciding who may do what and the Kubernetes audit log recording it.
weight: 20
verified: v1.15.0-e2e.242, 2026-12-21
---
Every HeimdallOS node serves the API group `node.heimdallos.dev`, and the cluster's kube-apiserver serves it next to its own resources through the API Aggregation Layer. You manage nodes with the `kubectl` and kubeconfig you already have: `kubectl get nodeinfos` shows every node, `kubectl get links` shows network interfaces, and creating a `Reboot`, a `Reset` or an `Upgrade` object reboots, resets or upgrades a node. Kubernetes RBAC decides who may read node state and who may reboot, reset or upgrade a node, and the Kubernetes audit log records every request.

Before this API, node operations went through `talosctl` alone, with client certificates of their own that Kubernetes RBAC did not cover and whose use did not appear in the Kubernetes audit log. Giving someone access to node logs meant giving them a `talosconfig`, and taking it back meant rotating certificates. With the node API, granting access is a `ClusterRoleBinding` and taking it back is deleting the binding. `talosctl` keeps working as before, and the plan in [design 0001](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0001-kubectl-node-api.md) is to retire it once this API covers every task. Until then, [the thin talosctl](/docs/how-to/talosctl-alias/) accepts the familiar commands for the tasks on this page, sends them to this API and prints the `kubectl` command that does the same.

Everything on this page except the upgrade was recorded on 11 December 2026 by the end-to-end test of HeimdallOS, on a cluster of one control plane node and one worker in QEMU, running the test build v1.15.0-e2e.81 and Kubernetes v1.38.0-rc.1, with `kubectl` v1.38.0. The upgrade was recorded by the same test on 21 December 2026 on test build v1.15.0-e2e.242, and that run, [50926156569](https://github.com/HeimdallOS/heimdall/actions/runs/50926156569), repeated every other step of this page as well. The node API ships in the first HeimdallOS release made after it was merged in [HeimdallOS/heimdall#48](https://github.com/HeimdallOS/heimdall/pull/48), and the `Upgrade` resource in the first release after [HeimdallOS/heimdall#196](https://github.com/HeimdallOS/heimdall/pull/196).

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

The test cluster listed 182 resource types. Most of them are generated from the resources that the node keeps about itself, such as network links, addresses, routes, disks and volumes, so a new kind of node state appears in `kubectl` without a change to the API. Resources that hold secrets, such as certificates and keys, are left out. A few resources are written by hand: `nodeinfos`, `nodeservices` and `etcdmembers` for reading, and `reboots`, `resets`, `upgrades` and `kubernetesupgrades` for actions.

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

## Upgrade a node

An `Upgrade` object installs another HeimdallOS version on a node from an installer image, the same image that `talosctl upgrade --image` takes. The node pulls the image and checks it, cordons and drains itself, writes the new version next to the running one and reboots into it. Once it is back, it uncordons itself. [Upgrade HeimdallOS node by node and roll back](/docs/how-to/upgrade-heimdallos/) explains in which order to upgrade the nodes of a larger cluster and what to check between them.

The upgrade below was recorded on the test build v1.15.0-e2e.242 in [run 50926156569](https://github.com/HeimdallOS/heimdall/actions/runs/50926156569). The test built a second installer, v1.15.0-e2e.242-upgrade, which differs from the first one only in its version, and served it from a registry on the test machine at `172.20.1.1:5005`. On your cluster, name a published installer image instead, such as `ghcr.io/heimdallos/installer:v1.15.0-heimdall.3`.

![kubectl upgrades the worker and then the control plane node, and kubectl get nodeinfos shows the new version on both, pauses shortened to three seconds](kubectl-upgrade.gif)

Recording: [kubectl-upgrade.cast](kubectl-upgrade.cast).

Save the request as `upgrade-worker.yaml`:

```yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Upgrade
metadata:
  generateName: upgrade-
spec:
  nodeName: e2e-qemu-worker-1
  image: 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade
```

A server-side dry run lets the node check the request and report the version it runs now, without pulling the image:

```console
$ kubectl create -f upgrade-worker.yaml --dry-run=server -o yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: Upgrade
metadata:
  creationTimestamp: "2026-12-21T23:57:07Z"
  generateName: upgrade-
  labels:
    node.heimdallos.dev/name: e2e-qemu-worker-1
  name: upgrade-g488k
spec:
  image: 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade
  nodeName: e2e-qemu-worker-1
status:
  fromVersion: v1.15.0-e2e.242
  message: node e2e-qemu-worker-1 would install 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade;
    the image has not been pulled
  phase: DryRun
```

Create it without `--dry-run` to upgrade the node:

```console
$ kubectl create -f upgrade-worker.yaml -o jsonpath='{.metadata.name} {.status.phase}: {.status.message}{"\n"}'
upgrade-k82xf Accepted: node e2e-qemu-worker-1 is installing 172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.242-upgrade and will reboot into it
```

`Accepted` means that the node pulled and checked the image and started the upgrade. An image that the registry does not have, for example because of a typo in the tag, makes `kubectl create` fail with the error from the node, and nothing changes on the node. In the test, `upgrade-missing.yaml` named the tag `does-not-exist`:

```console
$ kubectl create -f upgrade-missing.yaml
Error from server (BadRequest): error when creating "upgrade-missing.yaml": node e2e-qemu-worker-1 refused the upgrade to 172.20.1.1:5005/heimdallos/installer:does-not-exist: pulling the installer image "172.20.1.1:5005/heimdallos/installer:does-not-exist": 1 error(s) occurred:
	failed to pull image "172.20.1.1:5005/heimdallos/installer:does-not-exist": failed to resolve reference "172.20.1.1:5005/heimdallos/installer:does-not-exist": 172.20.1.1:5005/heimdallos/installer:does-not-exist: not found
```

When the pull takes longer than 12 seconds, the request returns `Accepted` with a message saying that the pull is still running, and the node goes on with the upgrade; an error after that point is written to the log of the node's `nodeapi` service.

Follow the upgrade with `kubectl get nodeinfos`. In the test, the worker ran the new version, was ready and could take pods again 24 seconds after it accepted the request:

```console
$ kubectl get nodeinfos
NAME                      NODE                      TYPE           VERSION                   STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.242           running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.242-upgrade   running   true
```

A control plane node is upgraded with the same object, with its name in `spec.nodeName`. While it reboots, the kube-apiserver on it stops, so in a cluster with one control plane node `kubectl` gets no answer until the node is back. In the test that took a minute and a half:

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

Both nodes run the new version, and `kubectl get nodes` shows that neither of them stayed cordoned.

On a control plane node, the API refuses an upgrade that would leave etcd without quorum while the node reboots. For this check, the etcd member on the node counts as lost for the time of the reboot, and so does every member that already does not answer. With three healthy members the upgrade goes ahead, because two members keep quorum; with two members, or with three of which one does not answer, the request is refused with a message that names `spec.allowQuorumLoss`. A cluster with a single etcd member is not refused, because any upgrade of its only control plane node stops etcd for the reboot, with `talosctl` as well. Set `spec.allowQuorumLoss: true` only when you accept that the cluster stops accepting changes until the node is back.

The spec takes two more options. `stage: true` writes the upgrade to the node and applies it at the next reboot instead of rebooting at once, and `rebootMode` is `default` or `powercycle`, as for `talosctl upgrade --reboot-mode`.

## Give access with Kubernetes RBAC

The control plane registers three cluster roles: `node.heimdallos.dev:reader` reads every resource of the group and service logs, `node.heimdallos.dev:operator` can also reboot nodes, and `node.heimdallos.dev:admin` can also reset and upgrade them and [upgrade Kubernetes](/docs/how-to/upgrade-kubernetes/). Bind them like any other cluster role. In the test, a service account got the reader role:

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

The first version serves `get`, `list` and `create` and has two limits. It does not support `watch`, so `kubectl get -w` and controllers that watch these resources are refused. Reboots, resets and upgrades are not stored after the node accepts them: `kubectl create` returns the object with its status, and `kubectl get reboots`, `kubectl get resets` and `kubectl get upgrades` are refused, because there is nothing to read. To follow an action, watch the node with `kubectl get nodeinfo` or `kubectl get node`.

## Undo

A reboot or a reset cannot be undone through the API. An upgrade can be undone on the node with `talosctl rollback`, described in [Roll back a node](/docs/how-to/upgrade-heimdallos/#roll-back-a-node); the API has no rollback yet. To take access away, delete the binding, and the service account if you created one for the purpose:

```bash
kubectl delete clusterrolebinding e2e-node-reader
kubectl delete serviceaccount -n default node-reader
```

## Troubleshooting

If `kubectl` does not know a resource type of the group, check that the API group is registered and available with `kubectl get apiservice v1alpha1.node.heimdallos.dev`. The control plane nodes register it once Kubernetes is up and keep it registered; nodes that still run Talos during a [move from Talos](/docs/how-to/move-from-talos/) do not serve the group, so manage them with `talosctl` until every node runs HeimdallOS.

If a list shows some nodes and not others, the control plane could not reach the missing nodes on port 50003 at the internal IP address of their Kubernetes `Node` object. Check that the address is right and that a firewall between the nodes lets the port through.

If a reset or an upgrade is refused with a message about `confirmNodeName` or `allowQuorumLoss`, the node applied a safety rule, and the message says which value it expects. A refusal that says `is forbidden` comes from Kubernetes RBAC: bind a role that allows the action.

## Frequently asked questions

**Do I still need talosctl?** Not to read node state and service logs, or to reboot, reset and upgrade nodes. `talosctl` and the gRPC node API keep working unchanged, so tools built on them, such as the Terraform provider and Cluster API providers, are not affected. Other tasks, such as changing the machine configuration and rolling back an upgrade, are planned for later versions of the API. If you prefer the `talosctl` commands you know, [the thin talosctl](/docs/how-to/talosctl-alias/) runs them through this API.

**Who can reset a node?** Only users whom Kubernetes RBAC allows to create `resets.node.heimdallos.dev`, for example through the `node.heimdallos.dev:admin` cluster role, and only with the node's hostname as confirmation.

**Does the API work before the cluster exists?** Not in this version: the control plane registers the API group once Kubernetes runs, so you create the cluster and manage its nodes before that point with `talosctl`.

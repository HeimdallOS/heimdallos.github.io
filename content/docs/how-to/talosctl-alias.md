---
title: Run talosctl commands through kubectl
description: Keep typing the talosctl commands you know while HeimdallOS sends them to the node API through kubectl and prints the kubectl command that does the same.
weight: 21
verified: v1.15.0-e2e.294, 2026-12-31
---
HeimdallOS nodes serve the API group `node.heimdallos.dev`, and [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows how to read node state and reboot, reset or upgrade nodes with `kubectl`, with Kubernetes RBAC deciding who may do what. People who come from Talos know these tasks as `talosctl` commands, and their scripts and habits use them. The thin talosctl lets them keep those commands while they move to `kubectl`: it accepts the familiar command, prints the `kubectl` command that does the same, and runs it with your kubeconfig. Each time you use it, you see the new form of the command you typed.

The thin talosctl ships next to the full `talosctl` in every HeimdallOS release after [HeimdallOS/heimdall#242](https://github.com/HeimdallOS/heimdall/pull/242), as `talosctl-alias-<os>-<arch>` for Linux and macOS on amd64 and arm64. The full `talosctl` is still published, because some tasks, such as bootstrapping a cluster and changing the machine configuration, are not in the node API yet. The plan in [design 0001](https://github.com/HeimdallOS/heimdall/blob/main/docs/design/0001-kubectl-node-api.md) is to retire the full `talosctl` once the node API covers those tasks.

Everything on this page was recorded on 31 December 2026 by the end-to-end test of HeimdallOS, on a cluster of one control plane node and one worker in QEMU, running the test build v1.15.0-e2e.294 and Kubernetes v1.38.0: [journal of the test in GitHub Actions](https://github.com/HeimdallOS/heimdall/actions/runs/52897264566).

![The thin talosctl reads disks, services, a link, etcd members and a kubelet log, runs a reset dry run, and refuses a reset without confirmation, bootstrap, an IP address and --talosconfig](talosctl-alias.gif)

Recording: [talosctl-alias.cast](talosctl-alias.cast).

## Before you start

You need `kubectl` on your `PATH` and a kubeconfig whose user may use the node API; [Give access with Kubernetes RBAC](/docs/how-to/manage-nodes-with-kubectl/#give-access-with-kubernetes-rbac) lists the roles. The thin talosctl reads no `talosconfig` and uses no client certificates of its own: it runs `kubectl`, so it uses the current context of your kubeconfig, or the context you pass with `--context`.

Download the binary for your machine from the [release page](https://github.com/HeimdallOS/heimdall/releases) and install it under the name `talosctl` in a directory on your `PATH`, for example on Linux with amd64:

```console
$ install -m 0755 talosctl-alias-linux-amd64 ~/.local/bin/talosctl
```

If you still need the full `talosctl` for the tasks the node API does not cover, keep it under another name, such as `talosctl-full`.

## Read node state

Name nodes with the hostnames that `kubectl get nodes` shows. Before it runs anything, the thin talosctl prints the `kubectl` command on standard error, and then the output of `kubectl` follows:

```console
$ talosctl get disks -n e2e-qemu-worker-1
kubectl get disks.node.heimdallos.dev -l 'node.heimdallos.dev/name in (e2e-qemu-worker-1)'
NAME                      NODE                ID      SIZE    READ ONLY   TRANSPORT   ROTATIONAL   WWID   MODEL   SERIAL
e2e-qemu-worker-1.loop0   e2e-qemu-worker-1   loop0   91 MB   true
e2e-qemu-worker-1.vda     e2e-qemu-worker-1   vda     16 GB   false       virtio      true
```

`get` works for every resource type of the node API, and a resource ID after the type selects one object. Output flags such as `-o jsonpath=...` pass through to `kubectl`:

```console
$ talosctl get links lo -n e2e-qemu-worker-1 -o jsonpath={.metadata.name}
kubectl get links.node.heimdallos.dev e2e-qemu-worker-1.lo -o 'jsonpath={.metadata.name}'
e2e-qemu-worker-1.lo
```

`services` and `etcd members` read the resources `nodeservices` and `etcdmembers`. Without `-n`, `etcd members` lists the members of the whole cluster:

```console
$ talosctl services -n e2e-qemu-worker-1
kubectl get nodeservices.node.heimdallos.dev -l 'node.heimdallos.dev/name in (e2e-qemu-worker-1)'
NAME                           NODE                SERVICE      STATE     HEALTH
e2e-qemu-worker-1.apid         e2e-qemu-worker-1   apid         Running   healthy
e2e-qemu-worker-1.kubelet      e2e-qemu-worker-1   kubelet      Running   healthy
...

$ talosctl etcd members
kubectl get etcdmembers.node.heimdallos.dev
NAME                      NODE                      ID                 HOSTNAME                  LEARNER
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   fbaa0a4502da6d56   e2e-qemu-controlplane-1   false
```

The service list is shortened on this page; the recording shows all eleven services.

## Read the log of a service

`logs` reads the `log` subresource of a node service. `--tail` becomes `tailLines`, and `--follow` keeps the stream open:

```console
$ talosctl logs kubelet -n e2e-qemu-worker-1 --tail 5
kubectl get --raw '/apis/node.heimdallos.dev/v1alpha1/nodeservices/e2e-qemu-worker-1.kubelet/log?tailLines=5'
{"ts":1798690553907.1506,"caller":"kubelet/pod_container_deletor.go:56","msg":"DeleteContainer returned error",...}
...
{"ts":1798690555530.571,"caller":"kubelet/kubelet_volumes.go:161","msg":"Cleaned up orphaned pod volumes dir",...}
```

## Reboot, reset and upgrade a node

`reboot`, `reset` and `upgrade` create a `Reboot`, a `Reset` or an `Upgrade` object through the node API, with the same checks as when you create the object with `kubectl` yourself. A reset needs `--confirm-node-name` with the name of the node, and `--dry-run` asks the API for the plan without changing anything:

```console
$ talosctl reset -n e2e-qemu-worker-1 --confirm-node-name e2e-qemu-worker-1 --dry-run
printf '%s' '{"apiVersion":"node.heimdallos.dev/v1alpha1","kind":"Reset","metadata":{},"spec":{"allowQuorumLoss":false,"confirmNodeName":"e2e-qemu-worker-1","graceful":true,"nodeName":"e2e-qemu-worker-1","reboot":false}}' | kubectl create --raw '/apis/node.heimdallos.dev/v1alpha1/resets?dryRun=All' -f -
{"apiVersion":"node.heimdallos.dev/v1alpha1","kind":"Reset",...,"status":{"message":"node e2e-qemu-worker-1 would be reset","phase":"DryRun","summary":"You are about to RESET (wipe) 1 node: ..."}}
```

The summary in the answer is the plan that [Reset and wipe a node safely](/docs/how-to/reset-and-wipe/) describes. Run the same command without `--dry-run` to reset the node.

`upgrade` takes `--image` and one node, and sends only the options you set: `--stage`, `--reboot-mode`, and `--force`, which becomes `allowQuorumLoss`. [Upgrade a node](/docs/how-to/manage-nodes-with-kubectl/#upgrade-a-node) explains these fields. The recording on this page does not run a reboot or an upgrade through the thin talosctl, because they would restart the test node. Both commands send the same `Reboot` and `Upgrade` objects that the page on kubectl creates, and in the same run the end-to-end test rebooted the worker by creating such a `Reboot` object with `kubectl`.

## What the thin talosctl refuses

The thin talosctl refuses everything that the node API cannot do yet, before it runs anything, and says what to use instead. It exits with status 1, so a script that depends on such a command stops at that point:

```console
$ talosctl reset -n e2e-qemu-worker-1
talosctl alias: reset needs --confirm-node-name=e2e-qemu-worker-1; use kubectl create with spec.confirmNodeName for an explicit confirmation

$ talosctl bootstrap
talosctl alias: bootstrap: No node API equivalent is implemented; use the full talosctl for this operation.

$ talosctl get links -n 10.5.0.2
talosctl alias: node "10.5.0.2" must be a hostname from kubectl get nodes; IP address selection is not implemented

$ talosctl services --talosconfig /dev/null
talosctl alias: service --talosconfig: Use KUBECONFIG and --context with credentials for the node API instead.
```

The commands it translates are `get`, `services` and `service`, `etcd members`, `logs`, `reboot`, `reset`, `upgrade`, [`upgrade-k8s`](/docs/how-to/upgrade-kubernetes/#upgrade-with-talosctl), `config contexts` and `config context`. Every other `talosctl` command, such as `bootstrap`, `apply-config`, `rollback` or `cluster create`, needs the full `talosctl`. So do the flags that the node API has no field for, such as `--preserve` on `upgrade`.

## Undo

The thin talosctl changes nothing by itself: to stop using it, replace it with the full `talosctl`, or remove it from your `PATH`. A reboot, a reset or an upgrade that it started is undone in the same way as one started with `kubectl`, as [Undo](/docs/how-to/manage-nodes-with-kubectl/#undo) describes.

## Troubleshooting

If a command fails after the thin talosctl printed the `kubectl` command, the error comes from `kubectl` or from the node API. Run the printed command yourself to see the same error, and check your context and roles with `kubectl auth can-i get nodeinfos.node.heimdallos.dev`. If `kubectl` is not on your `PATH`, the thin talosctl stops with an error that names `kubectl`.

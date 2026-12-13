---
title: Upgrade Kubernetes
description: Move a HeimdallOS cluster to a newer Kubernetes version with talosctl upgrade-k8s, after checking the plan with a dry run.
weight: 110
---
Upgrade Kubernetes when a patch release fixes a bug or a vulnerability, or when you need a newer minor version. On HeimdallOS, Kubernetes is not a package on the node. Its components run from container images named in the machine configuration, so an upgrade changes those names on every node and waits until each component restarts with the new image. `talosctl upgrade-k8s` does this for the whole cluster in a safe order: the API servers first, one node at a time, then the controller managers, the schedulers, kube-proxy, the kubelets, and finally the manifests that the cluster was bootstrapped with.

The Kubernetes version is independent of the HeimdallOS version. Upgrading one does not upgrade the other; [Upgrade HeimdallOS node by node](/docs/how-to/upgrade-heimdallos/) covers the operating system.

This page was recorded on 11 December 2026 on a cluster of three control plane nodes and one worker, running HeimdallOS v1.15.0-dev.8 and Kubernetes v1.37.1, which we upgraded to v1.37.4. A small web service ran during the upgrade, and a script on the host asked it for a page once a second.

## Before you start

You need `talosctl` and a `talosconfig` with the `os:admin` role, and the target version must be one that your HeimdallOS version supports; the command checks this for every node before it changes anything. Read the Kubernetes release notes of the target version, in particular the list of removed APIs when you move to a new minor version.

`talosctl upgrade-k8s` talks to one control plane node with `-n` and finds the other nodes through Kubernetes. Run it against any control plane node.

## Check the plan with a dry run

Start with `--dry-run`. It detects the current version, finds the nodes, checks that the target version is compatible, pulls the new images onto the nodes, and prints every change it would make, without making any:

```console
$ talosctl -n 10.5.0.2 upgrade-k8s --to 1.37.4 --dry-run
automatically detected the lowest Kubernetes version 1.37.1
discovered controlplane nodes ["10.5.0.2" "10.5.0.3" "10.5.0.4"]
discovered worker nodes ["10.5.0.5"]
> "10.5.0.2": Talos version 1.15.0-dev.8 is compatible with Kubernetes version 1.37.4
> "10.5.0.3": Talos version 1.15.0-dev.8 is compatible with Kubernetes version 1.37.4
> "10.5.0.4": Talos version 1.15.0-dev.8 is compatible with Kubernetes version 1.37.4
> "10.5.0.5": Talos version 1.15.0-dev.8 is compatible with Kubernetes version 1.37.4
 > "10.5.0.2": pre-pulling registry.k8s.io/kube-apiserver:v1.37.4
 ...
 > "10.5.0.5": pre-pulling ghcr.io/siderolabs/kubelet:v1.37.4
updating "kube-apiserver" to version "1.37.4"
 > "10.5.0.2": starting update
 > update kube-apiserver: 1.37.1 -> 1.37.4
 > skipped in dry-run
 ...
updating kubelet to version "1.37.4"
 > "10.5.0.5": starting update
 > update kubelet: 1.37.1 -> 1.37.4
 > skipped in dry-run
updating manifests (dry run)
 < unchanged Secret/kube-system/bootstrap-token-q8r7gz
 ...
 < unchanged Deployment/kube-system/coredns
 < unchanged DaemonSet/kube-system/kube-proxy
```

Read the list of manifests at the end. The bootstrap manifests (flannel, kube-proxy, CoreDNS and the roles they need) are applied again during the upgrade, and the dry run tells you which of them would change. In our run none did, because the new version did not change them. In this build the compatibility check said "Talos version"; builds made after [pull request #90](https://github.com/HeimdallOS/heimdall/pull/90) say "node version" instead.

The dry run pulls the images, so the real run that follows does not wait for downloads. In this run the kubelet image came from `ghcr.io/siderolabs/kubelet`, the default of the build we recorded. Builds made after pull request #90 default to `ghcr.io/heimdallos/kubelet`, an image that HeimdallOS builds from the signed kubelet binaries of the Kubernetes project, so that nodes do not pull from Sidero's registry unless their configuration names it. On such a build, `upgrade-k8s` moves a node that still runs Sidero's image to the HeimdallOS one and prints a ` > kubelet image repository: ...` line when it does; pass `--kubelet-image ghcr.io/siderolabs/kubelet` to keep Sidero's image. [Names and defaults](/docs/explanation/names-and-defaults/#the-kubelet-image) shows that run.

## Run the upgrade

Run the same command without `--dry-run`:

```console
$ talosctl -n 10.5.0.2 upgrade-k8s --to 1.37.4
automatically detected the lowest Kubernetes version 1.37.1
discovered controlplane nodes ["10.5.0.2" "10.5.0.3" "10.5.0.4"]
discovered worker nodes ["10.5.0.5"]
...
updating "kube-apiserver" to version "1.37.4"
 > "10.5.0.2": starting update
 > update kube-apiserver: 1.37.1 -> 1.37.4
 > "10.5.0.2": machine configuration patched
 > "10.5.0.2": waiting for kube-apiserver pod update
 > "10.5.0.2": kube-apiserver: waiting, config version mismatch: got "1", expected "2"
 > "10.5.0.2": kube-apiserver: pod is not ready, waiting
 < "10.5.0.2": successfully updated
 > "10.5.0.3": starting update
 ...
updating kubelet to version "1.37.4"
 > "10.5.0.2": starting update
 > update kubelet: 1.37.1 -> 1.37.4
 > "10.5.0.2": machine configuration patched
 > "10.5.0.2": waiting for kubelet restart
 > "10.5.0.2": waiting for node update
 < "10.5.0.2": successfully updated
 ...
updating manifests
 > skipped ClusterRole/flannel: no changes
 ...
 < configured DaemonSet/kube-system/kube-proxy
--- a/apps/v1.DaemonSet/kube-system/kube-proxy
+++ b/apps/v1.DaemonSet/kube-system/kube-proxy
@@ -50,7 +50,7 @@
             fieldRef:
               apiVersion: v1
               fieldPath: status.podIP
+        image: registry.k8s.io/kube-proxy:v1.37.4
-        image: registry.k8s.io/kube-proxy:v1.37.1
         imagePullPolicy: IfNotPresent
         name: kube-proxy
waiting for kubernetes objects to be fully reconciled
done
```

For each component on each node, `talosctl` patches the machine configuration of the node with the new image and waits until the node has restarted the component and the pod is ready. The line `config version mismatch: got "1", expected "2"` repeats while the node is still running the pod of the old configuration; it is a waiting message, not an error. kube-proxy runs as a DaemonSet, so it is updated through the manifests at the end, and the diff shows the new image.

![Upgrading Kubernetes from v1.37.1 to v1.37.4, with the dry run first, pauses shortened to three seconds](upgrade-k8s.gif)

Recording: [upgrade-k8s.cast](upgrade-k8s.cast).

## Check the result

```console
$ kubectl get nodes
NAME                 STATUS   ROLES           AGE   VERSION
ops-controlplane-1   Ready    control-plane   14m   v1.37.4
ops-controlplane-2   Ready    control-plane   14m   v1.37.4
ops-controlplane-3   Ready    control-plane   13m   v1.37.4
ops-worker-1         Ready    <none>          13m   v1.37.4
$ kubectl -n kube-system get pods -l tier=control-plane -o custom-columns=NAME:.metadata.name,IMAGE:.spec.containers[0].image
NAME                                         IMAGE
kube-apiserver-ops-controlplane-1            registry.k8s.io/kube-apiserver:v1.37.4
kube-apiserver-ops-controlplane-2            registry.k8s.io/kube-apiserver:v1.37.4
kube-apiserver-ops-controlplane-3            registry.k8s.io/kube-apiserver:v1.37.4
kube-controller-manager-ops-controlplane-1   registry.k8s.io/kube-controller-manager:v1.37.4
kube-controller-manager-ops-controlplane-2   registry.k8s.io/kube-controller-manager:v1.37.4
kube-controller-manager-ops-controlplane-3   registry.k8s.io/kube-controller-manager:v1.37.4
kube-scheduler-ops-controlplane-1            registry.k8s.io/kube-scheduler:v1.37.4
kube-scheduler-ops-controlplane-2            registry.k8s.io/kube-scheduler:v1.37.4
kube-scheduler-ops-controlplane-3            registry.k8s.io/kube-scheduler:v1.37.4
```

The `VERSION` column is the version of the kubelet on each node, and the images of the control plane pods show the version of the control plane. The upgrade took eight minutes, from 12:52:33 to 13:00:28. The web service answered all 464 requests that the probe script sent in that time:

```console
$ ~/day2/probe-summary.sh
attempts: 464, answered: 464, failed: 0
```

## Undo the upgrade

Run `talosctl upgrade-k8s` again with the old version as the target, for example `--to 1.37.1`. Within one minor version this works the same way as an upgrade. Going back to an older minor version is not supported by Kubernetes once the API servers have written objects in a newer format, so restore from an [etcd snapshot](/docs/how-to/back-up-and-restore-etcd/) taken before the upgrade if you have to undo a minor upgrade.

## Troubleshooting

The command stops at `waiting, config version mismatch`
: The node has not applied the new configuration yet, or the component does not start with the new image. Look at the node with `talosctl -n <node> service kubelet` and `talosctl -n <node> logs kubelet`, and at the static pod with `kubectl -n kube-system describe pod <component>-<node>`. A component that fails to start with the new version usually logs the reason, such as a removed flag in `extraArgs` of the machine configuration.

The command reports that the version is not compatible
: The HeimdallOS version on that node does not support the target Kubernetes version. Upgrade HeimdallOS first, then run `upgrade-k8s` again.

The upgrade stopped in the middle
: It is safe to run the same command again. It does not patch a node whose component already runs the target image, so it continues with the components and nodes that are left. We did not interrupt an upgrade in our run.

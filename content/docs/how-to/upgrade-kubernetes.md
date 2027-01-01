---
title: Upgrade Kubernetes
description: Move a HeimdallOS cluster to a newer Kubernetes version with talosctl upgrade-k8s, after checking the plan with a dry run.
weight: 110
verified: v1.15.0-e2e.366, 2026-12-31
---
Upgrade Kubernetes when a patch release fixes a bug or a vulnerability, or when you need a newer minor version. On HeimdallOS, Kubernetes is not a package on the node. Its components run from container images named in the machine configuration, so an upgrade changes those names on every node and waits until each component restarts with the new image. `talosctl upgrade-k8s` does this for the whole cluster in a safe order: the API servers first, one node at a time, then the controller managers, the schedulers, kube-proxy, the kubelets, and finally the manifests that the cluster was bootstrapped with.

The Kubernetes version is independent of the HeimdallOS version. Upgrading one does not upgrade the other; [Upgrade HeimdallOS node by node](/docs/how-to/upgrade-heimdallos/) covers the operating system.

This page was recorded on 11 December 2026 on a cluster of three control plane nodes and one worker, running HeimdallOS v1.15.0-dev.8 and Kubernetes v1.37.1, which we upgraded to v1.37.4. A small web service ran during the upgrade, and a script on the host asked it for a page once a second.

[Objects without a manifest](#objects-without-a-manifest) was recorded on 31 December 2026 on another cluster, with one control plane node (`172.20.1.2`) and one worker. It needs [HeimdallOS/heimdall#261](https://github.com/HeimdallOS/heimdall/pull/261) and ran with the test build `v1.15.0-e2e.366` of that pull request ([run](https://github.com/HeimdallOS/heimdall/actions/runs/53040987162)).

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

Read the list of manifests at the end. The bootstrap manifests (flannel, kube-proxy, CoreDNS and the roles they need) are applied again during the upgrade, and the dry run tells you which of them would change. In our run none did, because the new version did not change them. The compatibility check still says "Talos version", because this message comes from code inherited from Talos.

The dry run pulls the images, so the real run that follows does not wait for downloads. The kubelet image still comes from `ghcr.io/siderolabs/kubelet`, which HeimdallOS uses until it publishes its own kubelet image.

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

## Objects without a manifest

The last step of an upgrade applies the manifests of one control plane node. This is not the node you name with `-n`, but the first control plane node in the node list of Kubernetes, which the command prints at the start in the line `discovered controlplane nodes`. The manifests are the bootstrap manifests and the ones you added with [KubeInlineManifestConfig](/docs/reference/configuration/kubernetes/kubeinlinemanifestconfig/) or [KubeExternalManifestConfig](/docs/reference/configuration/kubernetes/kubeexternalmanifestconfig/). The same step deletes an object that an earlier upgrade or the bootstrap created and that is in no manifest any more.

So you delete such an object by removing its manifest from the configuration of every control plane node, because any of them can be the first one in the list, and running `upgrade-k8s` again. The version can stay the same:

```console
$ cat dashboards-off.yaml
apiVersion: v1alpha1
kind: KubeExternalManifestConfig
name: dashboards
$patch: delete
$ talosctl -n 172.20.1.2 patch machineconfig --patch @dashboards-off.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 172.20.1.2
Applied configuration without a reboot
$ talosctl -n 172.20.1.2 upgrade-k8s --to 1.38.0 | grep -vE 'skipped|unchanged'
...
updating manifests
 < deleted ConfigMap/default/dashboards
...
$ kubectl get configmap dashboards
Error from server (NotFound): configmaps "dashboards" not found
```

![Removing a manifest from the configuration and deleting its object with upgrade-k8s](removed-manifest.gif)

Recording: [removed-manifest.cast](removed-manifest.cast).

### When a manifest was not downloaded

The node downloads a manifest from a URL again after every boot. If the server does not answer, the node has no manifest, although you did not remove it. `talosctl` notices this and stops before it changes anything. The error names the node whose manifests it checked:

```console
$ cat dashboards.yaml
apiVersion: v1alpha1
kind: KubeExternalManifestConfig
name: dashboards
url: http://172.20.1.1:8099/dashboards.yaml
$ talosctl -n 172.20.1.2 upgrade-k8s --to 1.38.0
automatically detected the lowest Kubernetes version 1.38.0
discovered controlplane nodes ["172.20.1.2"]
discovered worker nodes ["172.20.1.3"]
> "172.20.1.2": Talos version 1.15.0-e2e.366 is compatible with Kubernetes version 1.38.0
> "172.20.1.3": Talos version 1.15.0-e2e.366 is compatible with Kubernetes version 1.38.0
node "172.20.1.2": the sync deletes the objects which are not in a manifest of this node, and it does not have all manifests:
  "dashboards" is not there
see "talosctl logs controller-runtime" for the reason, then make the URL work or remove the manifest from the machine configuration, or delete nothing with --manifests-no-prune
```

The log of the node has the reason. Here nothing listens on that port:

```console
$ talosctl -n 172.20.1.2 logs controller-runtime | grep 'error downloading' | tail -n 1
172.20.1.2: 2026-12-31T22:57:03.585Z ERROR controller failed {"component": "controller-runtime", "controller": "k8s.ExtraManifestController", "error": "1 error occurred:\n\t* error downloading \"http://172.20.1.1:8099/dashboards.yaml\": Get \"http://172.20.1.1:8099/dashboards.yaml\": dial tcp 172.20.1.1:8099: connect: connection refused\n\n"}
```

There are three ways to go on:

- Make the URL work. The node keeps trying, so wait until the errors in the log stop and run the command again.
- Remove the manifest from the configuration, as shown above, if you do not need its objects any more.
- Add `--manifests-no-prune`. This run then deletes nothing, not even the objects of a manifest you removed on purpose.

A dry run does not stop. It prints the same text as a warning, and the plan at the end shows what would be lost:

```console
$ talosctl -n 172.20.1.2 upgrade-k8s --to 1.38.0 --dry-run | grep -v unchanged
...
WARNING: without --dry-run the sync stops here: node "172.20.1.2": the sync deletes the objects which are not in a manifest of this node, and it does not have all manifests:
  "dashboards" is not there
...
updating manifests (dry run)
 < Pruned ConfigMap/default/dashboards
...
$ kubectl get configmap dashboards
NAME         DATA   AGE
dashboards   1      2m10s
```

![upgrade-k8s stops because a manifest was not downloaded, and the dry run shows what it would delete](missing-manifest.gif)

Recording: [missing-manifest.cast](missing-manifest.cast).

## Undo the upgrade

Run `talosctl upgrade-k8s` again with the old version as the target, for example `--to 1.37.1`. Within one minor version this works the same way as an upgrade. Going back to an older minor version is not supported by Kubernetes once the API servers have written objects in a newer format, so restore from an [etcd snapshot](/docs/how-to/back-up-and-restore-etcd/) taken before the upgrade if you have to undo a minor upgrade.

## Troubleshooting

The command stops at `waiting, config version mismatch`
: The node has not applied the new configuration yet, or the component does not start with the new image. Look at the node with `talosctl -n <node> service kubelet` and `talosctl -n <node> logs kubelet`, and at the static pod with `kubectl -n kube-system describe pod <component>-<node>`. A component that fails to start with the new version usually logs the reason, such as a removed flag in `extraArgs` of the machine configuration.

The command reports that the version is not compatible
: The HeimdallOS version on that node does not support the target Kubernetes version. Upgrade HeimdallOS first, then run `upgrade-k8s` again.

The command says that the node `does not have all manifests`
: The error names the node whose manifests the command checked, and each following line names what that node lacks. There are three reasons. If the line says `"<name>" is not there`, the node could not download that manifest from its URL; see [When a manifest was not downloaded](#when-a-manifest-was-not-downloaded). If the line says `the default manifests, such as CoreDNS, are not there`, the node has restarted and has not rendered its default manifests yet; wait a minute and run the command again. If the line says `two manifests have the name "<name>", and the node keeps only one of them`, the node runs a release older than [HeimdallOS/heimdall#261](https://github.com/HeimdallOS/heimdall/pull/261), which stores two manifests with the same name as one. Rename one of them, or upgrade HeimdallOS on that node first: from #261 on, the node adds a number to the later name, for example `cni (2)`, and applies both manifests.

The upgrade stopped in the middle
: It is safe to run the same command again. It does not patch a node whose component already runs the target image, so it continues with the components and nodes that are left. We did not interrupt an upgrade in our run.

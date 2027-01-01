---
title: Upgrade Kubernetes
description: Move a HeimdallOS cluster to another Kubernetes version with kubectl by creating a KubernetesUpgrade, check the plan with a server-side dry run, follow the upgrade and cancel it.
weight: 110
verified: v1.15.0-e2e.396, 2027-01-01
---
Upgrade Kubernetes when a patch release fixes a bug or a vulnerability, or when you need a newer minor version. On HeimdallOS, Kubernetes is not a package on the node. Its components run from container images named in the machine configuration, so an upgrade changes those names on every node and waits until each component restarts with the new image. The upgrade does this for the whole cluster in a safe order: the API servers first, one node at a time, then the controller managers, the schedulers, kube-proxy, the kubelets, and finally the manifests that the cluster was bootstrapped with.

You start the upgrade with `kubectl`, by creating a `KubernetesUpgrade` object in the node API `node.heimdallos.dev`, which [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) introduces. The control plane node that receives the request runs the upgrade itself in its `nodeapi` service, the service that serves the node API on every node, so the upgrade goes on when your laptop closes or your connection drops. Kubernetes RBAC decides who may start an upgrade. `talosctl upgrade-k8s` still works. The thin talosctl, the `talosctl` that HeimdallOS ships, turns it into the same `KubernetesUpgrade`, and the full talosctl inherited from Talos runs the upgrade from your machine as before.

The Kubernetes version is independent of the HeimdallOS version. Upgrading one does not upgrade the other; [Upgrade HeimdallOS node by node](/docs/how-to/upgrade-heimdallos/) covers the operating system.

The `kubectl` part of this page was recorded on 1 January 2027 by the end-to-end test of HeimdallOS, on a cluster of one control plane node and one worker in QEMU, running the test build v1.15.0-e2e.396 and Kubernetes v1.38.0. Kubernetes v1.38.1 had no images yet, so the test moved the cluster to the release candidate v1.38.0-rc.1 with `kubectl` and back to v1.38.0 with the thin talosctl: see the [log of the test in GitHub Actions](https://github.com/HeimdallOS/heimdall/actions/runs/53061040716). The part about the full talosctl was recorded on 11 December 2026 on a cluster of three control plane nodes and one worker. `KubernetesUpgrade` ships in the first HeimdallOS release made after [HeimdallOS/heimdall#270](https://github.com/HeimdallOS/heimdall/pull/270).

[Objects without a manifest](#objects-without-a-manifest) was recorded on 31 December 2026 on another cluster, with one control plane node (`172.20.1.2`) and one worker. It needs [HeimdallOS/heimdall#261](https://github.com/HeimdallOS/heimdall/pull/261) and ran with the test build `v1.15.0-e2e.366` of that pull request ([run](https://github.com/HeimdallOS/heimdall/actions/runs/53040987162)).

## Before you start

You need `kubectl` and a kubeconfig for the cluster. Starting and canceling an upgrade needs the `node.heimdallos.dev:admin` cluster role, the same role that upgrading the operating system needs. A user who only follows an upgrade needs the `node.heimdallos.dev:reader` cluster role.

Every control plane node must run a HeimdallOS release that serves `kubernetesupgrades`. The node that receives the request asks the other control plane nodes first. If one of them runs an older release, the node refuses the upgrade and names that node, so finish an upgrade of the operating system before you upgrade Kubernetes.

The target version must be one that your HeimdallOS version supports; the upgrade checks this for every node before it changes anything. Read the Kubernetes release notes of the target version, in particular the list of removed APIs when you move to a new minor version.

## Describe the upgrade

Write the upgrade into a file. Only `toVersion` is required:

```console
$ cat kubernetes-upgrade.yaml
apiVersion: node.heimdallos.dev/v1alpha1
kind: KubernetesUpgrade
metadata:
  generateName: kubernetes-upgrade-
spec:
  toVersion: 1.38.0-rc.1
  allowDowngrade: true
```

`generateName` gives every upgrade a name of its own, so you can create the same file again later. Our test needed `allowDowngrade: true`, because a release candidate counts as a lower version than the release it precedes. The server refuses a lower version without that field, so that a mistyped version does not take the cluster back. An upgrade to a newer version does not need it.

The other fields of `spec` are the options of `talosctl upgrade-k8s`:

- `fromVersion`: the version to upgrade from. When it is empty, the server detects the lowest version that kube-apiserver, kube-controller-manager, kube-scheduler and kube-proxy run.
- `prePullImages` and `upgradeKubelet`: whether to pull the new images onto the nodes before the upgrade and whether to upgrade the kubelets; both are true when they are not set.
- `apiServerImage`, `controllerManagerImage`, `schedulerImage`, `proxyImage` and `kubeletImage`: image repositories without a tag, for a cluster that pulls from a mirror; the tag `v<toVersion>` is added to them.
- `endpoint`: the Kubernetes API endpoint the upgrade reaches the cluster through, in the form `[https://]host[:port]`. When it is empty, the upgrade uses the cluster endpoint, the address of the Kubernetes API that the machine configuration of the nodes names.
- `timeout`: how long the whole upgrade may take, as a duration such as `90m`; one hour when it is not set and at most six hours. The server writes the value it uses into the spec.
- `manifests`: how the bootstrap manifests are synced, as the `--manifests-*` flags of `talosctl upgrade-k8s` set it. `force` recreates objects whose immutable fields change, `noPrune` keeps objects that the new manifests no longer contain, and `inventoryPolicy` is `MustMatch`, `AdoptIfNoInventory` or `AdoptAll`, `AdoptIfNoInventory` when it is not set. `reconcileTimeout` is how long the upgrade waits for the applied objects to become ready: five minutes when it is not set, zero to skip the wait, and always shorter than `timeout`.

## Check the plan with a dry run

Create the object with `--dry-run=server` first. The server checks the spec, detects the current version, checks that the upgrade path is supported and that no other upgrade runs, and then goes through the upgrade without changing anything:

```console
$ kubectl create -f kubernetes-upgrade.yaml --dry-run=server -o jsonpath='{.status.phase}: {.status.message}{"\n"}'
DryRun: the upgrade from Kubernetes 1.38.0 to 1.38.0-rc.1 passed the dry run; nothing was changed
```

The answer holds the last 200 lines of the log of the dry run in `status.log`, without the diffs of the manifests: `-o yaml` shows them, with every component and node the upgrade would change and the manifests that would change. The dry run does not pull images, because pulling changes the nodes and takes long, and it must finish within 30 seconds. When it does not finish in time, for example on a large cluster, the phase is `DryRunIncomplete` and the message names the checks that did not run, such as the check for APIs that the new version removes. A dry run that finds a problem, such as a removed API that the cluster still uses, returns the error.

## Start the upgrade

Create the object without `--dry-run`. The answer comes at once, with the phase `Accepted` and the node that runs the upgrade:

```console
$ kubectl create -f kubernetes-upgrade.yaml -o jsonpath='{.metadata.name} {.status.phase}: {.status.message}{"\n"}'
kubernetes-upgrade-prhfs Accepted: control plane node e2e-qemu-controlplane-1 is upgrading Kubernetes from 1.38.0 to 1.38.0-rc.1; follow it with kubectl get kubernetesupgrade kubernetes-upgrade-prhfs
```

Only one upgrade runs at a time. A second request during a running upgrade is refused with the name of the running upgrade:

```console
$ kubectl create -f kubernetes-upgrade.yaml
Error from server (Conflict): error when creating "kubernetes-upgrade.yaml": Operation cannot be fulfilled on kubernetesupgrades.node.heimdallos.dev "kubernetes-upgrade-zxsgh": Kubernetes upgrade kubernetes-upgrade-prhfs is running; only one runs at a time, so wait until kubectl get kubernetesupgrade kubernetes-upgrade-prhfs shows Succeeded or Failed
```

The name in quotes, `kubernetes-upgrade-zxsgh`, is the name that `generateName` gave to the refused request; the running upgrade is `kubernetes-upgrade-prhfs`.

## Follow the upgrade

`kubectl get kubernetesupgrades` shows the node that runs each upgrade, its phase and, in the `STEP` column, the last line of its log. The phase goes from `Accepted` to `Running` and ends as `Succeeded` or `Failed`:

```console
$ kubectl get kubernetesupgrades
NAME                       NODE                      PHASE     FROM     TO            STARTED                FINISHED   STEP
kubernetes-upgrade-prhfs   e2e-qemu-controlplane-1   Running   1.38.0   1.38.0-rc.1   2027-01-01T03:24:13Z              > "172.20.1.2": kube-apiserver: waiting, config version mismatch: got "1", expected "2"

$ kubectl get kubernetesupgrades -o wide
NAME                       NODE                      PHASE       FROM     TO            STARTED                FINISHED               STEP   MESSAGE
kubernetes-upgrade-prhfs   e2e-qemu-controlplane-1   Succeeded   1.38.0   1.38.0-rc.1   2027-01-01T03:24:13Z   2027-01-01T03:26:58Z   done   Kubernetes was upgraded from 1.38.0 to 1.38.0-rc.1
```

For each component on each node, the upgrade patches the machine configuration of the node with the new image and waits until the node has restarted the component and the pod is ready. The line `config version mismatch: got "1", expected "2"` repeats while the node still runs the pod of the old configuration; it is a waiting message, not an error. The upgrade keeps writing its progress while kube-apiserver on its node restarts. On a cluster with one control plane node, `kubectl` itself cannot reach the Kubernetes API during that restart, so run the command again after a few seconds.

The `log` subresource holds the whole log of the upgrade, the same lines that `talosctl upgrade-k8s` printed. `tailLines` limits it to the last lines:

```console
$ kubectl get --raw '/apis/node.heimdallos.dev/v1alpha1/kubernetesupgrades/kubernetes-upgrade-prhfs/log?tailLines=25'
 > skipped ClusterRole/flannel: no changes
 ...
 > skipped DaemonSet/kube-system/kube-flannel: no changes
 < configured DaemonSet/kube-system/kube-proxy
   (diff omitted: the node API does not keep diffs of manifests, which may hold Secret data)
waiting for kubernetes objects to be fully reconciled
done
```

kube-proxy runs as a DaemonSet, so it is updated through the manifests at the end. The log names every manifest object that the upgrade created, changed or deleted, but it keeps no diffs: a diff of a Secret holds the data of the Secret, and every holder of the reader role can read the log.

The upgrade also writes Kubernetes Events in `kube-system` when it starts, succeeds and fails, so alerts on Events see it:

```console
$ kubectl get events -n kube-system --field-selector involvedObject.name=kubernetes-upgrade-prhfs
LAST SEEN   TYPE     REASON                       OBJECT                                       MESSAGE
2m51s       Normal   KubernetesUpgradeRunning     kubernetesupgrade/kubernetes-upgrade-prhfs   control plane node e2e-qemu-controlplane-1 is upgrading Kubernetes from 1.38.0 to 1.38.0-rc.1; follow it with kubectl get kubernetesupgrade kubernetes-upgrade-prhfs
7s          Normal   KubernetesUpgradeSucceeded   kubernetesupgrade/kubernetes-upgrade-prhfs   Kubernetes was upgraded from 1.38.0 to 1.38.0-rc.1
```

A failed upgrade writes `KubernetesUpgradeFailed` with the type `Warning`.

![kubectl checks and starts a KubernetesUpgrade, cancels one, follows the next to Succeeded, and the thin talosctl takes the cluster back to v1.38.0, pauses shortened to three seconds](kubernetes-upgrade.gif)

Recording: [kubernetes-upgrade.cast](kubernetes-upgrade.cast).

## Check the result

```console
$ kubectl get nodes
NAME                      STATUS   ROLES           AGE   VERSION
e2e-qemu-controlplane-1   Ready    control-plane   18m   v1.38.0-rc.1
e2e-qemu-worker-1         Ready    <none>          18m   v1.38.0-rc.1

$ kubectl version -o json | jq -r .serverVersion.gitVersion
v1.38.0-rc.1
```

The `VERSION` column is the version of the kubelet on each node, and the server version is the version of kube-apiserver. `kubectl get kubernetesupgrade <name> -o yaml` shows the whole record, with the images the upgrade set and the nodes it upgraded:

```console
$ kubectl get kubernetesupgrade kubernetes-upgrade-prhfs -o yaml
...
status:
  controlPlaneNodes:
  - e2e-qemu-controlplane-1
  currentStep: done
  finishTime: "2027-01-01T03:26:58Z"
  fromVersion: 1.38.0
  images:
    apiServer: registry.k8s.io/kube-apiserver:v1.38.0-rc.1
    controllerManager: registry.k8s.io/kube-controller-manager:v1.38.0-rc.1
    kubelet: ghcr.io/siderolabs/kubelet:v1.38.0-rc.1
    proxy: registry.k8s.io/kube-proxy:v1.38.0-rc.1
    scheduler: registry.k8s.io/kube-scheduler:v1.38.0-rc.1
  logLines: 93
  message: Kubernetes was upgraded from 1.38.0 to 1.38.0-rc.1
  phase: Succeeded
  startTime: "2027-01-01T03:24:13Z"
  toVersion: 1.38.0-rc.1
  workerNodes:
  - e2e-qemu-worker-1
```

The kubelet image still comes from `ghcr.io/siderolabs/kubelet`, which HeimdallOS uses until it publishes its own kubelet image. The cluster keeps the records of the last 20 upgrades in ConfigMaps in `kube-system`; deleting an upgrade that ended deletes its record.

## Cancel an upgrade

Delete the object to cancel a running upgrade. In our test, the first upgrade was canceled right after it started:

```console
$ kubectl create -f kubernetes-upgrade.yaml -o jsonpath='{.metadata.name}{"\n"}'
kubernetes-upgrade-cl2px

$ kubectl delete kubernetesupgrade kubernetes-upgrade-cl2px
kubernetesupgrade.node.heimdallos.dev "kubernetes-upgrade-cl2px" deleted

$ kubectl get kubernetesupgrade kubernetes-upgrade-cl2px -o jsonpath='{.status.phase}: {.status.message}{"\n"}'
Failed: the upgrade from Kubernetes 1.38.0 to 1.38.0-rc.1 was canceled by admin; the steps done before stay done, and the log subresource shows them; create a new KubernetesUpgrade to continue
```

`kubectl` prints `deleted`, but the object stays as `Failed`, so that you can still read its log. A `kubectl` request reaches the control plane node behind the Kubernetes API endpoint of your kubeconfig. When that is the node that runs the upgrade, it stops the upgrade at once. When it is another control plane node, the upgrade stops within 30 seconds, and until then `kubectl get` still shows it as `Running`. The components that were upgraded before the cancel keep the new version. A new `KubernetesUpgrade` continues from where the canceled one stopped, because it detects the lowest version the components run and skips a component that already runs the target image. Deleting the object a second time removes its record.

The upgrade also ends as `Failed` when it runs longer than `spec.timeout` and when nodeapi on its node stops, for example because the node reboots. In both cases the message says so, and a new `KubernetesUpgrade` continues.

## Upgrade with talosctl

The thin talosctl, described in [Run talosctl commands through kubectl](/docs/how-to/talosctl-alias/), translates `talosctl upgrade-k8s` into a `KubernetesUpgrade`. It prints the `kubectl` commands it runs, then reads the object and its log every five seconds and prints the new lines, until the upgrade ends. It exits with 0 when the upgrade succeeded and with 1 and the message when it failed, as `talosctl upgrade-k8s` did, so scripts that call it keep working:

```console
$ talosctl upgrade-k8s --to 1.38.0
printf '%s' '{"apiVersion":"node.heimdallos.dev/v1alpha1","kind":"KubernetesUpgrade","metadata":{"generateName":"kubernetes-upgrade-"},"spec":{"toVersion":"1.38.0"}}' | kubectl create --raw /apis/node.heimdallos.dev/v1alpha1/kubernetesupgrades -f -
kubernetesupgrade.node.heimdallos.dev/kubernetes-upgrade-lqjv6 created
kubectl get --raw /apis/node.heimdallos.dev/v1alpha1/kubernetesupgrades/kubernetes-upgrade-lqjv6
kubectl get --raw '/apis/node.heimdallos.dev/v1alpha1/kubernetesupgrades/kubernetes-upgrade-lqjv6/log?sinceLine=0&untilLine=0'
note: talosctl upgrade-k8s ran until the upgrade ended, so these two commands run every 5s until the phase is Succeeded or Failed, for at most 1h10m0s; the log is read from the count of lines printed so far up to status.logLines
discovered controlplane nodes ["172.20.1.2"]
discovered worker nodes ["172.20.1.3"]
> "172.20.1.2": Talos version 1.15.0-e2e.396 is compatible with Kubernetes version 1.38.0
> "172.20.1.3": Talos version 1.15.0-e2e.396 is compatible with Kubernetes version 1.38.0
...
 > skipped Deployment/kube-system/coredns: no changes
 > skipped DaemonSet/kube-system/kube-flannel: no changes
 < configured DaemonSet/kube-system/kube-proxy
   (diff omitted: the node API does not keep diffs of manifests, which may hold Secret data)
waiting for kubernetes objects to be fully reconciled
done
Kubernetes upgrade kubernetes-upgrade-lqjv6 succeeded: Kubernetes was upgraded from 1.38.0-rc.1 to 1.38.0
```

Every flag of `talosctl upgrade-k8s` becomes the field of the spec with the same meaning: `--to` becomes `toVersion`, `--from` becomes `fromVersion`, `--apiserver-image` becomes `apiServerImage`, `--manifests-no-prune` becomes `manifests.noPrune`, and so on. `--dry-run` becomes a server-side dry run, and `-n` is not needed, because the node API reaches the cluster through your kubeconfig. The thin talosctl has no flag for `allowDowngrade` or `timeout`; use `kubectl` for an upgrade that needs them. When an upgrade runs longer than its `timeout` and ten more minutes, the thin talosctl stops waiting and exits with 1, and `kubectl get kubernetesupgrades` still shows the upgrade.

The full talosctl runs the upgrade from your machine instead. It talks to one control plane node with `-n` and finds the other nodes through Kubernetes, and it needs a `talosconfig` with the `os:admin` role. Its dry run pulls the images onto the nodes, so the real run that follows does not wait for downloads:

```console
$ talosctl -n 10.5.0.2 upgrade-k8s --to 1.37.4 --dry-run
automatically detected the lowest Kubernetes version 1.37.1
discovered controlplane nodes ["10.5.0.2" "10.5.0.3" "10.5.0.4"]
discovered worker nodes ["10.5.0.5"]
> "10.5.0.2": Talos version 1.15.0-dev.8 is compatible with Kubernetes version 1.37.4
...
 > "10.5.0.2": pre-pulling registry.k8s.io/kube-apiserver:v1.37.4
 ...
updating "kube-apiserver" to version "1.37.4"
 > "10.5.0.2": starting update
 > update kube-apiserver: 1.37.1 -> 1.37.4
 > skipped in dry-run
 ...
updating manifests (dry run)
 < unchanged Secret/kube-system/bootstrap-token-q8r7gz
 ...
 < unchanged DaemonSet/kube-system/kube-proxy
```

The compatibility check still says "Talos version", because this message comes from code inherited from Talos. Without `--dry-run`, the full talosctl prints the same steps as the log of a `KubernetesUpgrade`, and it also prints the diffs of the manifests, which the node API does not keep.

We recorded the full talosctl on a cluster of three control plane nodes and one worker, upgrading Kubernetes v1.37.1 to v1.37.4, while a script on the host asked a small web service for a page once a second. The upgrade took eight minutes, and the web service answered all 464 requests that the script sent in that time:

![Upgrading Kubernetes from v1.37.1 to v1.37.4 with the full talosctl, with the dry run first, pauses shortened to three seconds](upgrade-k8s.gif)

Recording: [upgrade-k8s.cast](upgrade-k8s.cast).

## Objects without a manifest

This section was recorded with the full talosctl. A `KubernetesUpgrade` runs the same code on the node, so it syncs the manifests of the same node in the same way.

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

Create a `KubernetesUpgrade` with the old version as `toVersion` and `allowDowngrade: true`, as our test did to go from v1.38.0 down to v1.38.0-rc.1. The thin talosctl has no flag for `allowDowngrade`, so undo an upgrade with `kubectl`. Within one minor version this works the same way as an upgrade. The server refuses to go back to an older minor version, because Kubernetes does not support it once the API servers have written objects in a newer format; restore from an [etcd snapshot](/docs/how-to/back-up-and-restore-etcd/) taken before the upgrade if you have to undo a minor upgrade.

## Troubleshooting

`kubectl create` is refused with a Conflict
: Another upgrade runs. Wait until `kubectl get kubernetesupgrades` shows it as `Succeeded` or `Failed`, or cancel it with `kubectl delete`.

`kubectl create` is refused because a control plane node does not serve kubernetesupgrades
: That node runs an older HeimdallOS release. Upgrade it, then create the upgrade again. When a control plane node does not answer, the message says that checking the node failed; the real upgrade is refused, and a dry run passes with a warning that the real upgrade would be refused.

`kubectl create` is refused because an etcd member has no control plane Node object
: A control plane node is a member of etcd, but Kubernetes has no Node object for it, so the upgrade would leave it out. Wait until its kubelet registers the node, or remove the member if the node is gone, then create the upgrade again.

The upgrade stops at `waiting, config version mismatch`
: The node has not applied the new configuration yet, or the component does not start with the new image. Look at the static pod with `kubectl -n kube-system describe pod <component>-<node>` and at the log of the kubelet with `kubectl get --raw /apis/node.heimdallos.dev/v1alpha1/nodeservices/<node>.kubelet/log?tailLines=50`, as [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows. A component that fails to start with the new version usually logs the reason, such as a removed flag in `extraArgs` of the machine configuration.

The upgrade says that the node `does not have all manifests`
: The error names the node whose manifests the command checked, and each following line names what that node lacks. There are three reasons. If the line says `"<name>" is not there`, the node could not download that manifest from its URL; see [When a manifest was not downloaded](#when-a-manifest-was-not-downloaded). If the line says `the default manifests, such as CoreDNS, are not there`, the node has restarted and has not rendered its default manifests yet; wait a minute and run the command again. If the line says `two manifests have the name "<name>", and the node keeps only one of them`, the node runs a release older than [HeimdallOS/heimdall#261](https://github.com/HeimdallOS/heimdall/pull/261), which stores two manifests with the same name as one. Rename one of them, or upgrade HeimdallOS on that node first: from #261 on, the node adds a number to the later name, for example `cni (2)`, and applies both manifests.

The upgrade reports that the version is not compatible
: The HeimdallOS version on that node does not support the target Kubernetes version. Upgrade HeimdallOS first, then create the upgrade again.

The upgrade is `Failed` with the message that it was interrupted
: The node that ran it stopped without writing a result, for example because it lost power, or it could not reach the Kubernetes API to write it. Until the lock of the upgrade expires, which takes up to five minutes, the upgrade still shows as `Running` and a new one is refused. The message names the node; the last steps are in the log of its `nodeapi` service, which `kubectl get --raw /apis/node.heimdallos.dev/v1alpha1/nodeservices/<node>.nodeapi/log?tailLines=50` shows. Create a new `KubernetesUpgrade`: it continues with the components and nodes that are left.

The dry run is `DryRunIncomplete`
: The dry run did not finish in 30 seconds. The message names the checks that did not run. Read the release notes of the target version for removed APIs, then start the upgrade; the real upgrade runs every check before it changes anything.

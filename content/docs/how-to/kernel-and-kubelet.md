---
title: Set kernel modules, sysctls, kubelet arguments, node labels and taints
description: Load a kernel module with parameters, change sysctls, pass extra arguments to kubelet, and give a node labels and taints from its machine configuration.
weight: 90
---
A HeimdallOS node has no shell and no `/etc/sysctl.d`, so settings that you would put into files on a general-purpose Linux host live in the machine configuration instead. This guide covers the ones that workloads ask for most often: a kernel module that a storage system needs, kernel parameters that a database expects, a kubelet flag, and the labels and taints that steer pods to the right nodes. Each of them takes effect without a reboot, with one exception for taints on workers that the last part of the guide explains.

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff) and nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8`, a test build made before the first release. All output on this page comes from that run; the recordings are [kernel.cast](kernel.cast), [kubelet.cast](kubelet.cast) and [taints.cast](taints.cast).

## Before you start

You need a running cluster with `talosctl` and `kubectl` access to it. The cluster in this guide was created in QEMU as in the [first cluster tutorial](/docs/tutorials/first-cluster/): the worker `cfg-worker-1` has the address `10.5.0.5`, and the first control plane node `cfg-controlplane-1` has `10.5.0.2`. The [patching guide](/docs/how-to/patch-and-apply/) explains how `talosctl patch` merges a patch into the configuration.

## Load a kernel module and change sysctls

The `nbd` module provides network block devices, which some storage systems use, and it is not loaded by default. The parameter `net.core.somaxconn` limits the queue of pending connections on a listening socket, and `vm.max_map_count` limits the memory areas of one process, which Elasticsearch and OpenSearch require to be at least 262144. Before the change:

```console
$ talosctl -n 10.5.0.5 read /proc/sys/net/core/somaxconn
4096
$ talosctl -n 10.5.0.5 read /proc/modules | grep -w nbd
```

A [KernelModuleConfig](/docs/reference/configuration/runtime/kernelmoduleconfig/) document names one module and its parameters, and a [SysctlConfig](/docs/reference/configuration/runtime/sysctlconfig/) document lists the kernel parameters by their `sysctl` names. Values are strings:

```console
$ cat kernel.yaml
apiVersion: v1alpha1
kind: KernelModuleConfig
name: nbd
parameters:
  - nbds_max=4
---
apiVersion: v1alpha1
kind: SysctlConfig
params:
  net.core.somaxconn: "65535"
  vm.max_map_count: "262144"
$ talosctl -n 10.5.0.5 patch machineconfig --patch @kernel.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

The kernel parameters change at once. The node keeps the value each parameter had before, so you can see what you changed:

```console
$ talosctl -n 10.5.0.5 read /proc/sys/net/core/somaxconn; talosctl -n 10.5.0.5 read /proc/sys/vm/max_map_count
65535
262144
$ talosctl -n 10.5.0.5 get kernelparamstatuses | grep -E 'somaxconn|max_map_count'
10.5.0.5   runtime     KernelParamStatus   proc.sys.net.core.somaxconn                           1         65535            4096      false
10.5.0.5   runtime     KernelParamStatus   proc.sys.vm.max_map_count                             1         262144           65530     false
```

The module is loaded at once too:

```console
$ talosctl -n 10.5.0.5 get kernelmodulespecs
NODE       NAMESPACE   TYPE               ID    VERSION
10.5.0.5   runtime     KernelModuleSpec   nbd   1
$ talosctl -n 10.5.0.5 read /proc/modules | grep -w nbd
nbd 65536 0 - Live 0x0000000000000000
```

After a reboot the node loads the module again with the same parameters, and the parameter took effect: `nbds_max=4` creates four devices instead of the default sixteen:

```console
$ talosctl -n 10.5.0.5 reboot
watching nodes: [10.5.0.5]
    * 10.5.0.5: post check passed
$ talosctl -n 10.5.0.5 read /proc/modules | grep -w nbd
nbd 65536 0 - Live 0x0000000000000000
$ talosctl -n 10.5.0.5 read /sys/module/nbd/parameters/nbds_max
4
$ talosctl -n 10.5.0.5 ls /dev | grep nbd
nbd0
nbd1
nbd2
nbd3
```

The node can load only modules that are built for its kernel and shipped in its image. A module from a third party, such as a driver that is not in the kernel tree, comes as a [system extension](/docs/how-to/system-extensions/).

![Loading the module and changing the sysctls, played at twice the real speed](kernel.gif)

## Pass an extra argument to kubelet

A worker runs at most 110 pods by default:

```console
$ kubectl get node cfg-worker-1 -o jsonpath='{.status.capacity.pods}{"\n"}'
110
```

The `extraArgs` field of [KubeletConfig](/docs/reference/configuration/kubernetes/kubeletconfig/) adds command-line flags to kubelet, written without the leading dashes. The same patch also gives the node labels and a taint through [KubeNodeConfig](/docs/reference/configuration/kubernetes/kubenodeconfig/); the next section shows what happened to them:

```console
$ cat kubelet.yaml
apiVersion: v1alpha1
kind: KubeletConfig
extraArgs:
  max-pods: "150"
---
apiVersion: v1alpha1
kind: KubeNodeConfig
labels:
  topology.kubernetes.io/zone: lab-a
  node.example.com/storage: ssd
taints:
  dedicated: storage:NoSchedule
$ talosctl -n 10.5.0.5 patch machineconfig --patch @kubelet.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

The node restarts kubelet with the new flag, and half a minute later the node reports the new capacity:

```console
$ sleep 30; kubectl get node cfg-worker-1 -o jsonpath='{.status.capacity.pods}{"\n"}'
150
$ talosctl -n 10.5.0.5 get kubeletspec -o yaml | grep max-pods
        - --max-pods=150
```

The `kubeletspec` resource shows the full command line that the node built for kubelet, which is the place to check when a flag seems to have no effect.

## Give a node labels and taints

Labels let you select nodes for pods, and a taint keeps every pod off the node unless the pod tolerates it, which reserves the node for a particular workload. After the patch above, the worker had neither:

```console
$ kubectl get node cfg-worker-1 --show-labels | tr ',' '\n' | grep -E 'zone|storage'
$ kubectl describe node cfg-worker-1 | grep -A1 Taints
Taints:             <none>
Unschedulable:      false
```

The node log explains why:

```console
$ talosctl -n 10.5.0.5 logs controller-runtime | grep -m1 'not allowed to modify taints'
10.5.0.5: 2026-12-11T13:49:22.684Z ERROR controller failed {"component": "controller-runtime", "controller": "k8s.NodeApplyController", "error": "2 error(s) occurred:\n\tnodes \"cfg-worker-1\" is forbidden: node \"cfg-worker-1\" is not allowed to modify taints\n\ttimeout"}
```

A worker updates its Node object in Kubernetes with the credentials of its kubelet, and the `NodeRestriction` admission plugin of the API server forbids a kubelet to change the taints of its node. The node sends labels and taints in one update, so the rejected taint also kept the labels from being applied. A worker gets its taints in a different way: the node writes them into the kubelet configuration, and kubelet sets them when it registers the node in Kubernetes:

```console
$ talosctl -n 10.5.0.5 read /etc/kubernetes/kubelet.yaml | grep -A3 registerWithTaints
registerWithTaints:
- effect: NoSchedule
  key: dedicated
  value: storage
```

So a taint that you add to the configuration of a new worker before it joins the cluster works from the start. For a worker that is already registered, move its pods away, delete its Node object and restart kubelet, which registers the node again with the taint:

```console
$ kubectl drain cfg-worker-1 --ignore-daemonsets --delete-emptydir-data
node/cfg-worker-1 cordoned
Warning: ignoring DaemonSet-managed Pods: kube-system/kube-flannel-nf4k7, kube-system/kube-proxy-nhrfn
node/cfg-worker-1 drained
$ kubectl delete node cfg-worker-1
node "cfg-worker-1" deleted
$ talosctl -n 10.5.0.5 service kubelet restart
NODE       RESPONSE
10.5.0.5   Service "kubelet" restarted
$ sleep 40; kubectl get node cfg-worker-1
NAME           STATUS   ROLES    AGE   VERSION
cfg-worker-1   Ready    <none>   38s   v1.38.0-rc.1
$ kubectl describe node cfg-worker-1 | grep -A1 Taints
Taints:             dedicated=storage:NoSchedule
Unschedulable:      false
$ kubectl get node cfg-worker-1 --show-labels | tr ',' '\n' | grep -E 'zone|storage'
node.example.com/storage=ssd
topology.kubernetes.io/zone=lab-a
```

The node came back with the taint and, since nothing blocks the update any more, with the labels.

A control plane node updates its Node object with administrator credentials, so it changes taints live:

```console
$ cat cp-taint.yaml
apiVersion: v1alpha1
kind: KubeNodeConfig
taints:
  dedicated: storage:NoSchedule
$ talosctl -n 10.5.0.2 patch machineconfig --patch @cp-taint.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
Applied configuration without a reboot
$ sleep 15; kubectl describe node cfg-controlplane-1 | grep -A2 Taints
Taints:             dedicated=storage:NoSchedule
                    node-role.kubernetes.io/control-plane:NoSchedule
Unschedulable:      false
```

![Registering the worker again and tainting a control plane node, played at twice the real speed](taints.gif)

## Undo the changes

Labels and taints are a map in `KubeNodeConfig`, and a strategic merge patch adds keys to a map but does not remove them. To remove one, edit the full configuration and apply it, as was done here for the taint on the control plane node:

```console
$ talosctl -n 10.5.0.2 get machineconfig v1alpha1 -o jsonpath='{.spec}' > cp1.yaml
$ sed -i '/^    dedicated: storage:NoSchedule$/d' cp1.yaml
$ talosctl -n 10.5.0.2 apply-config --file cp1.yaml
Applied configuration without a reboot
$ sleep 15; kubectl describe node cfg-controlplane-1 | grep -A2 Taints
Taints:             node-role.kubernetes.io/control-plane:NoSchedule
Unschedulable:      false
```

The file contains the secrets of the node, so delete it afterwards. The node removes only the labels and taints that it set itself and leaves alone those that someone added with `kubectl`. The same procedure removes a kubelet flag or a sysctl from the configuration. A `KernelModuleConfig` document is removed with a patch that has its header and `$patch: delete`.

## Troubleshooting

**Labels and taints from the configuration do not appear on a worker, and the `controller-runtime` log says `is not allowed to modify taints`.** The worker is already registered and cannot change its own taints. Register it again as shown above, or set the taint with `kubectl taint` and keep it in the configuration for future registrations.

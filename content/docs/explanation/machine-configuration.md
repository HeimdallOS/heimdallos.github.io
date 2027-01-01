---
title: "Machine configuration: documents, patches and how changes apply"
description: How a node's configuration is built from documents, how patches merge into it, and what happens on the node when you apply a change in each mode.
weight: 10
---
A HeimdallOS node has no shell and no package manager, so everything you would normally set by editing files under `/etc` lives in one place: the machine configuration. This page explains what that file is made of, how `talosctl` changes it, and what the node does with a change. The how-to guides in the [configuration section](/docs/how-to/) show the same mechanics on concrete tasks; this page is the background that makes their commands predictable.

## A configuration is a list of documents

The machine configuration is one YAML file that holds several documents separated by `---` lines. One of them, the `v1alpha1` document, carries the identity of the node and of the cluster: the machine type (control plane or worker), the token and certificate authorities that let the node join, and the cluster secrets. Every other document configures one area of the system and starts with the same header:

```yaml
apiVersion: v1alpha1
kind: LinkConfig
name: enp0s2
```

`kind` says what the document configures, for example a network link ([LinkConfig](/docs/reference/configuration/network/linkconfig/)), the kubelet ([KubeletConfig](/docs/reference/configuration/kubernetes/kubeletconfig/)) or a disk volume ([VolumeConfig](/docs/reference/configuration/block/volumeconfig/)). Documents that can appear more than once, such as one per network link, also have a `name`, and the pair of `kind` and `name` identifies the document. A document that can appear only once, such as [KubeletConfig](/docs/reference/configuration/kubernetes/kubeletconfig/), has no `name`.

The older single-document format put all of these settings under `machine:` and `cluster:` in the `v1alpha1` document. HeimdallOS still reads those fields, so a configuration written for an older Talos release keeps working, but `talosctl gen config` writes the new documents and the [reference](/docs/reference/configuration/) describes only them. On the worker of our test cluster, created with `talosctl cluster create` from the same commit as the nodes, the configuration had these documents after the first, untitled `v1alpha1` one:

```console
$ talosctl -n 10.5.0.5 get machineconfig v1alpha1 -o jsonpath='{.spec}' | grep '^kind:'
kind: DiscoveryIdentityConfig
kind: UnattendedInstallConfig
kind: ResolverConfig
kind: VolumeConfig
kind: FilesystemTrimConfig
kind: DiskSMARTConfig
kind: SecurityProfileConfig
kind: WorkloadResourceConfig
kind: HostnameConfig
kind: KubeClusterConfig
kind: KubeNodeConfig
kind: KubeletConfig
kind: KubeNetworkConfig
kind: KubeAPIServerCAConfig
kind: KubePrismConfig
kind: LinkAliasConfig
kind: DHCPv4Config
```

A control plane node has more of them, because it also carries the configuration of the Kubernetes control plane: the API server, the controller manager, the scheduler, kube-proxy and the Flannel network plugin.

The [reference](/docs/reference/configuration/) lists every document type, grouped by area.

## Where the configuration lives on the node

When a node receives a configuration, it validates it, writes it to the `STATE` partition of the system disk and loads it into memory. From that moment on, the configuration in memory is a resource like any other in the node's API, and `talosctl get machineconfig` shows it:

```console
$ talosctl -n 10.5.0.5 get machineconfig
NODE       NAMESPACE   TYPE            ID           VERSION
10.5.0.5   config      MachineConfig   persistent   3
10.5.0.5   config      MachineConfig   v1alpha1     4
```

The resource `v1alpha1` is the configuration the node runs with, and `persistent` is the copy on the `STATE` partition. They differ in two situations: after a change in `staged` mode the saved copy is ahead of the running one, and after a change in `try` mode the running copy is ahead of the saved one.

The node does not act on the file directly. Inside `machined`, a set of controllers watches the configuration resource and turns it into other resources: a [LinkConfig](/docs/reference/configuration/network/linkconfig/) document becomes link and address specifications, which the network controllers apply to the kernel; a [KubeletConfig](/docs/reference/configuration/kubernetes/kubeletconfig/) document becomes the kubelet specification, which the kubelet service is restarted with. When the configuration changes, each controller recomputes its output and changes only what differs. This is why most changes take effect within seconds and without a reboot.

## How talosctl changes the configuration

There are three ways to change a node's configuration, and they all end in the same API call, `ApplyConfiguration`, which carries the complete new file.

`talosctl apply-config --file node.yaml` sends a file you keep yourself. Use it when the configuration is generated and stored outside the cluster, for example in Git.

`talosctl patch machineconfig --patch @patch.yaml` reads the current configuration from the node, applies the patch on your machine and sends the result back. You never see the full file, and the parts of the configuration you do not touch stay exactly as they were on the node, including secrets you might not have locally.

`talosctl edit machineconfig` opens the current configuration in an editor and sends what you save.

`talosctl patch` and `apply-config --config-patch` accept two kinds of patches. A strategic merge patch is a set of documents in the same format as the configuration. The patcher matches each patch document to a document in the configuration by `apiVersion`, `kind` and `name`. If a match exists, the patch is merged into the document: a field with a single value, such as a port or a flag, is replaced, a map is merged key by key, and a list is appended to, so a patch that lists one new host name adds it to the names already there. A few list fields are replaced as a whole instead, for example the pod and service subnets in [KubeNetworkConfig](/docs/reference/configuration/kubernetes/kubenetworkconfig/) and the search domains in [ResolverConfig](/docs/reference/configuration/network/resolverconfig/), because appending to them would produce a configuration that makes no sense. A patch can also ask for this itself: with `$patch: replace` as the first item it [replaces the list](/docs/how-to/patch-and-apply/#replace-or-clear-a-list). The network interfaces in `machine.network.interfaces` of the `v1alpha1` document are merged item by item: a patch item changes the interface with the same name or the same `deviceSelector`. Before [HeimdallOS/heimdall#231](https://github.com/HeimdallOS/heimdall/pull/231), a selector with `physical: true` never matched the one already in the configuration, so the patch added a second interface; now it changes the existing one. If there is no match, the patch document is added as a new document. To remove a document, write its header and the line `$patch: delete`:

```yaml
apiVersion: v1alpha1
kind: StaticHostConfig
name: 10.5.0.1
$patch: delete
```

A JSON patch (RFC 6902) is a list of operations such as `add`, `replace` and `remove` with a path. It changes one document, which it [selects by kind and name](/docs/how-to/patch-and-apply/#change-one-document-with-a-json-patch). Without a target it works only on a configuration that consists of the `v1alpha1` document alone.

## What the node does with a change

`ApplyConfiguration` first validates the new configuration against the running node; an invalid file is rejected and nothing changes. Then the `--mode` flag decides where the new configuration goes.

| Mode | Written to the `STATE` partition | Loaded into memory | What you see |
|---|---|---|---|
| `auto` (default) | yes | yes | The change takes effect now and survives a reboot |
| `no-reboot` | yes | yes | The same as `auto` in this release |
| `staged` | yes | no | Nothing changes until the next reboot, which loads the new file |
| `try` | no | yes | The change takes effect now and is reverted after the timeout, one minute by default |

In older Talos releases, `auto` rebooted the node when a change could not be applied live, and a separate `reboot` mode rebooted it every time. In this release every change is applied live, so `auto` behaves as `no-reboot`, and the API rejects the `reboot` mode with the message "the REBOOT mode is not supported, please use AUTO or NO_REBOOT modes instead". If you want a change to take effect only through a reboot, stage it and reboot the node yourself.

A `try` configuration lives only in memory. If you apply another configuration in `auto` or `no-reboot` mode before the timeout, that configuration becomes permanent and the rollback is cancelled. The simplest way to keep a tried change is therefore to read the running configuration with `talosctl get machineconfig v1alpha1` and apply it with `talosctl apply-config`; applying the same patch again would merge it a second time and repeat every list item it adds. If you apply a second `try` before the first one expires, the timer restarts and the rollback still returns the node to the configuration it had before the first `try`. A reboot during the try period also discards the change, because the file on the `STATE` partition was never replaced.

`--dry-run` sends the same request but stops after validation and returns a diff between the current configuration and the new one, so you can review a patch before it reaches the node:

```console
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts.yaml --dry-run
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Dry run summary:
Applied configuration without a reboot (skipped in dry-run).
Config diff:

--- a
+++ b
@@ -115,3 +115,9 @@
 apiVersion: v1alpha1
 kind: DHCPv4Config
 name: net0
+---
+apiVersion: v1alpha1
+kind: StaticHostConfig
+name: 10.5.0.1
+hostnames:
+    - gateway.lab
```

The examples on this page come from the recordings of the [patching guide](/docs/how-to/patch-and-apply/), made on 11 December 2026 on a QEMU cluster of HeimdallOS v1.15.0-dev.8, a test build before the first release.

## Settings that act at a specific moment

Applying a configuration live does not mean that every field changes something immediately. Some fields describe an action that happens at one moment in the life of the node, and changing them later only affects the next time that moment comes:

- The installer image and the installation disk in [UnattendedInstallConfig](/docs/reference/configuration/runtime/unattendedinstallconfig/) are used when the node installs itself to disk. To change the operating system or its extensions on a running node, run `talosctl upgrade` with a new image; the [system extensions guide](/docs/how-to/system-extensions/) shows this.
- The size and encryption of the system volumes in [VolumeConfig](/docs/reference/configuration/block/volumeconfig/) are used when the node prepares the volume at boot. Encryption is set when `STATE` and `EPHEMERAL` are created on the first boot after installation, and a larger `maxSize` for `EPHEMERAL` takes effect at the next reboot; the [storage guide](/docs/how-to/disks-and-volumes/) shows both.

Everything else, such as addresses, routes, DNS servers, registry mirrors, kernel modules, sysctls, kubelet arguments, node labels and KubeSpan, is reconciled as soon as the configuration changes; the configuration guides show each of them take effect without a reboot.

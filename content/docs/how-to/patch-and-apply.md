---
title: Patch a machine configuration and apply it
description: Change one setting on a running node with a patch, preview the change, and choose whether it takes effect now, after a reboot, or only for a trial period.
weight: 20
---
Every setting of a HeimdallOS node lives in its machine configuration, so changing a node means changing that file. You rarely want to rewrite the whole file: a patch describes only what changes, `talosctl` merges it into the configuration that the node already has, and the `--mode` flag decides when the result takes effect. This guide adds a host name to `/etc/hosts` on a worker and walks through every mode: applying a change now, staging it for the next reboot, and trying it with an automatic rollback. The [explanation of machine configuration](/docs/explanation/machine-configuration/) describes the mechanics behind these commands.

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff) and nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8`, a test build made before the first release. All output on this page comes from that run; the recording is [patch.cast](patch.cast).

## Before you start

You need a running cluster and a `talosctl` configuration that can reach it. The [first cluster tutorial](/docs/tutorials/first-cluster/) shows how to create one in QEMU. The cluster on this page has three control plane nodes (`10.5.0.2` to `10.5.0.4`) and one worker, `10.5.0.5`, and every command targets the worker with `-n 10.5.0.5`.

## Look at the current configuration

The node keeps its configuration as a resource. `talosctl get machineconfig` lists two copies of it:

```console
$ talosctl -n 10.5.0.5 get machineconfig
NODE       NAMESPACE   TYPE            ID           VERSION
10.5.0.5   config      MachineConfig   persistent   3
10.5.0.5   config      MachineConfig   v1alpha1     4
```

`v1alpha1` is the configuration the node runs with now, and `persistent` is the copy saved on disk, which the node loads when it boots. Usually they are the same; they differ while a change is staged or tried, as the sections below show.

The configuration is a list of documents. Print the kind of each one:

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

The first document of the file, the `v1alpha1` document with the node's identity and secrets, has no `kind` line and is not in this list. Each document type is described in the [configuration reference](/docs/reference/configuration/).

## Write a patch and preview it

A patch is written in the same format as the configuration. This one adds a [StaticHostConfig](/docs/reference/configuration/network/statichostconfig/) document, which puts a line into `/etc/hosts`:

```console
$ cat hosts.yaml
apiVersion: v1alpha1
kind: StaticHostConfig
name: 10.5.0.1
hostnames:
  - gateway.lab
```

With `--dry-run`, the node validates the patched configuration and returns the difference without applying it:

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

The configuration had no `StaticHostConfig` document named `10.5.0.1`, so the patch adds one at the end. If such a document had existed, the patch would have been merged into it.

## Apply a change now

Without `--mode`, the patch is applied in `auto` mode. The node saves the new configuration and applies it at once:

```console
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ talosctl -n 10.5.0.5 read /etc/hosts
127.0.0.1 localhost
10.5.0.5  cfg-worker-1
::1       localhost ip6-localhost ip6-loopback
ff02::1   ip6-allnodes
ff02::2   ip6-allrouters
10.5.0.1  gateway.lab
```

`--mode no-reboot` does the same thing in this release, because every change is applied without a reboot. The next patch has the same document header, so it is merged into the existing document. Lists in a merge are appended to, not replaced, so the patch contains only the new host name:

```console
$ cat hosts-more.yaml
apiVersion: v1alpha1
kind: StaticHostConfig
name: 10.5.0.1
hostnames:
  - registry.lab
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts-more.yaml --mode no-reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ talosctl -n 10.5.0.5 read /etc/hosts | grep lab
10.5.0.1  gateway.lab registry.lab
```

Older Talos releases also had a `reboot` mode. `talosctl` no longer accepts it:

```console
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts-more.yaml --mode reboot
invalid argument "reboot" for "-m, --mode" flag: possible options are: auto, no-reboot, staged, try
```

## Stage a change for the next reboot

In `staged` mode the node saves the new configuration to disk but keeps running with the old one. The change takes effect when the node boots:

```console
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts-cp1.yaml --mode staged
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Staged configuration to be applied after the next reboot
$ talosctl -n 10.5.0.5 read /etc/hosts | grep lab
10.5.0.1  gateway.lab registry.lab
$ talosctl -n 10.5.0.5 reboot
watching nodes: [10.5.0.5]
    * 10.5.0.5: post check passed
$ talosctl -n 10.5.0.5 read /etc/hosts | grep lab
10.5.0.1  gateway.lab registry.lab
10.5.0.2  cp1.lab
```

`hosts-cp1.yaml` has the same form as `hosts.yaml`, with the address `10.5.0.2` and the name `cp1.lab`. Staging is useful when you want several changes to take effect together, or during a maintenance window when the node is going to reboot anyway.

## Try a change with an automatic rollback

In `try` mode the node applies the change at once but does not save it, and it returns to the previous configuration when the timeout expires. Use it for changes that can cut you off from the node, such as network settings: if the new configuration breaks the connection, the node restores the old one without your help.

```console
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts-cp2.yaml --mode try --timeout 1m
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
The config is applied in 'try' mode and will be automatically reverted back in 1m0s
$ talosctl -n 10.5.0.5 read /etc/hosts | grep lab
10.5.0.1  gateway.lab registry.lab
10.5.0.2  cp1.lab
10.5.0.3  cp2.lab
$ sleep 70
$ talosctl -n 10.5.0.5 read /etc/hosts | grep lab
10.5.0.1  gateway.lab registry.lab
10.5.0.2  cp1.lab
$ talosctl -n 10.5.0.5 logs machined | grep -E 'apply config request|rolling back'
10.5.0.5: 2026/12/11 13:06:09.543939 [talos] apply config request: mode try
10.5.0.5: 2026/12/11 13:07:09.546969 [talos] rolling back the configuration
```

The `machined` log shows that the rollback came exactly one minute after the change. To keep a change you tried, save the configuration the node runs with and apply it before the timeout expires; the node then writes it to disk and cancels the rollback:

```console
$ talosctl -n 10.5.0.5 get machineconfig v1alpha1 -o jsonpath='{.spec}' > worker.yaml
$ talosctl -n 10.5.0.5 apply-config --file worker.yaml
```

The [networking guide](/docs/how-to/networking/) does this with a real change. Do not apply the same patch a second time instead: the second patch is merged into the configuration that already contains the first one, and every list in it, such as a list of routes, ends up with each item twice. The file `worker.yaml` contains the node's secrets, so delete it afterwards.

![Applying a patch in each mode, played at twice the real speed](patch.gif)

## Change the v1alpha1 document

The first document of the configuration has no header, and a patch for it is written as a plain YAML fragment of that document. This patch adds a name to the certificate of the node's API:

```console
$ cat certsans-v1alpha1.yaml
machine:
  certSANs:
    - worker-1.lab
$ talosctl -n 10.5.0.5 patch machineconfig --patch @certsans-v1alpha1.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ talosctl -n 10.5.0.5 get machineconfig v1alpha1 -o jsonpath='{.spec}' | grep -A2 certSANs
    certSANs:
        - worker-1.lab
    features:
```

The fields of this document are listed in the [v1alpha1 reference](/docs/reference/configuration/v1alpha1/config/). `talosctl` also accepts JSON patches (RFC 6902), but only for configurations that consist of the `v1alpha1` document alone. Every configuration generated by this release has several documents, so a JSON patch fails:

```console
$ cat certsans.yaml
- op: add
  path: /machine/certSANs/-
  value: worker-1.lab
$ talosctl -n 10.5.0.5 patch machineconfig --patch @certsans.yaml
JSON6902 patches are not supported for multi-document machine configuration
```

## Remove a document

To remove a document, write its header and the line `$patch: delete`:

```console
$ cat hosts-cp1-delete.yaml
apiVersion: v1alpha1
kind: StaticHostConfig
name: 10.5.0.2
$patch: delete
$ talosctl -n 10.5.0.5 patch machineconfig --patch @hosts-cp1-delete.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ talosctl -n 10.5.0.5 read /etc/hosts | grep lab
10.5.0.1  gateway.lab registry.lab
```

The same form undoes every change on this page: a delete patch for the `StaticHostConfig` document named `10.5.0.1` removes the remaining line from `/etc/hosts`. A list item, such as the name in `certSANs`, cannot be removed by a merge patch, because merging only adds to lists. To remove it, run `talosctl -n 10.5.0.5 edit machineconfig` and delete the line in the editor, or apply a complete configuration file with `talosctl apply-config`.

## Check that a change worked

`talosctl patch` prints `Applied configuration without a reboot` or `Staged configuration to be applied after the next reboot` when the node has accepted the change. The node rejects a configuration that fails validation, and then nothing changes. To see whether the change did what you wanted, look at the result on the node, as this page does with `talosctl read /etc/hosts`, or at the resource that the change produces, which the other configuration guides show for networking, storage and Kubernetes settings.

## Troubleshooting

**`JSON6902 patches are not supported for multi-document machine configuration`.** Rewrite the patch as a strategic merge patch: a YAML fragment of the `v1alpha1` document, or a document with a header, as shown above.

**`invalid argument "reboot" for "-m, --mode" flag`.** The `reboot` mode was removed. Stage the change with `--mode staged` and run `talosctl reboot`.

**`connection refused` right after `talosctl reboot`.** `talosctl reboot` returns when the node reports that it has booted, but the node's API can refuse connections for a few more seconds. In our first recording, a patch sent immediately after the reboot failed with `dial tcp 10.5.0.5:50000: connect: connection refused`, and the same command succeeded twenty seconds later.

**A host name appears twice in `/etc/hosts`.** In our first attempt the second patch repeated `gateway.lab` next to `registry.lab`, and the line became `10.5.0.1  gateway.lab gateway.lab registry.lab`, because lists are appended to. Put only the new items into a patch for a list.

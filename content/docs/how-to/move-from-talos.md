---
title: Move a cluster from Talos to HeimdallOS
description: Upgrade a running Talos cluster to HeimdallOS node by node with its workloads running, switch discovery to a service inside the cluster, and move a node back to Talos.
weight: 10
verified: v1.15.0-dev.8, 2026-12-11
---
HeimdallOS keeps the Talos API and the machine configuration format, so moving a cluster to it is an operating system upgrade, not a reinstallation. You upgrade one node at a time with `talosctl upgrade` and the HeimdallOS installer image, and each node keeps its machine configuration, its etcd data and the volumes of its pods.

This guide follows one recorded run on 11 December 2026. We created a Talos v1.14.8 cluster of three control plane nodes and one worker with KubeSpan enabled, started a stateful application and a web service on it, and upgraded all four nodes to HeimdallOS while a client sent a request to the service every second. The probe sent 1,390 requests over the whole run, from before the first upgrade to after the last check, and the service answered every one of them. etcd kept its three members throughout, and the stateful application continued counting from the value it had written to its volume before the worker restarted. Afterwards we moved discovery from `discovery.talos.dev` to a service inside the cluster and upgraded one control plane node back to Talos.

!!! note "Which version this page uses"
    The run used HeimdallOS v1.15.0-dev.8, a test build of the release workflow made from commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff). The images of that build are not public, so the test machine pulled them from `ghcr.io` through a registry mirror that holds a GitHub token. A public release needs no mirror. This guide will be recorded again on v1.15.0-heimdall.1, the first release.

The migration commands and output below come from that run. The compatibility sections record separate checks on 13 December 2026. The recordings below the steps are the run itself; download the `.cast` files and replay them with `asciinema play`.

## The test cluster

The cluster ran in QEMU virtual machines on one Ubuntu 26.04 machine with 8 vCPUs and 16 GB of memory, which was itself a virtual machine with nested virtualization. `talosctl` v1.14.8 created it from the Talos v1.14.8 boot images, with KubeSpan enabled and the default discovery service of Talos:

```console
$ talosctl version --client --short
Client:
Talos v1.14.8
$ sudo --preserve-env=HOME talosctl cluster create dev --name mig --controlplanes 3 --workers 1 --with-kubespan \
    --disk 10240 --registry-mirror ghcr.io=http://10.5.0.1:5000 --with-uefi=false \
    --vmlinuz-path ~/dl/talos-v1.14.8/vmlinuz-amd64 --initrd-path ~/dl/talos-v1.14.8/initramfs-amd64.xz
generating PKI and tokens
creating state directory in "/home/demo/.talos/clusters/mig"
creating network mig
...
NAME                 TYPE           IP         CPU    RAM      DISK
mig-controlplane-1   controlplane   10.5.0.2   2.00   2.1 GB   11 GB
mig-controlplane-2   controlplane   10.5.0.3   2.00   2.1 GB   11 GB
mig-controlplane-3   controlplane   10.5.0.4   2.00   2.1 GB   11 GB
mig-worker-1         worker         10.5.0.5   2.00   2.1 GB   11 GB
$ kubectl get nodes -o wide
NAME                 STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE          KERNEL-VERSION          CONTAINER-RUNTIME
mig-controlplane-1   Ready    control-plane   64s   v1.37.1   10.5.0.2      <none>        Talos (v1.14.8)   6.18.67-talos (amd64)   containerd://2.3.8
mig-controlplane-2   Ready    control-plane   63s   v1.37.1   10.5.0.3      <none>        Talos (v1.14.8)   6.18.67-talos (amd64)   containerd://2.3.8
mig-controlplane-3   Ready    control-plane   67s   v1.37.1   10.5.0.4      <none>        Talos (v1.14.8)   6.18.67-talos (amd64)   containerd://2.3.8
mig-worker-1         Ready    <none>          68s   v1.37.1   10.5.0.5      <none>        Talos (v1.14.8)   6.18.67-talos (amd64)   containerd://2.3.8
$ talosctl -n 10.5.0.5 get kubespanpeerstatuses
NODE       NAMESPACE   TYPE                 ID                                             VERSION   LABEL                ENDPOINT         STATE   RX       TX
10.5.0.5   kubespan    KubeSpanPeerStatus   I/Loa+vi90rALoZRlK/xPRD9/MyzLeNb4dOqXrHfVns=   11        mig-controlplane-3   10.5.0.4:51820   up      173492   73112
10.5.0.5   kubespan    KubeSpanPeerStatus   ZWWvdows1pCcE//ForLC1vwWE8BFX6CTrR5cP5mW8EE=   10        mig-controlplane-1   10.5.0.2:51820   up      326396   240284
10.5.0.5   kubespan    KubeSpanPeerStatus   qypeL9FkBqttNl5nFkZ1a+c+DaDmbYNf5WaSxZQaUyQ=   8         mig-controlplane-2   10.5.0.3:51820   up      74128    63844
```

The `--registry-mirror` flag points the nodes at the mirror for the private test images, and `--with-uefi=false` boots the virtual machines with BIOS, because UEFI firmware starts slowly under nested virtualization.

![Creating the Talos cluster, played at four times the real speed](create.gif)

Recording: [mig-1-create.cast](mig-1-create.cast).

### The workload

Two applications ran on the cluster during the whole move; their manifests are in [workload.yaml](workload.yaml):

- `counter` is a StatefulSet with one pod that adds one to a number in a file on its volume every second and appends a line to a log each time it starts. The volume comes from the [local-path provisioner](https://github.com/rancher/local-path-provisioner), so it lives on the disk of the worker node, and the pod can only run there.
- `web` is a Deployment of three replicas behind a NodePort Service. The replicas tolerate the control plane taint and are spread over different nodes, and a PodDisruptionBudget keeps at least two of them running while a node is drained.

A probe on the test machine, [probe.sh](probe.sh), sent one request per second to the Service. Like a load balancer in front of the cluster, it tried the nodes in turn and counted a request as failed only when no node answered within a second.

```console
$ kubectl -n demo get pods,pvc -o wide
NAME                       READY   STATUS    RESTARTS   AGE   IP           NODE                 NOMINATED NODE   READINESS GATES
pod/counter-0              1/1     Running   0          29s   10.244.0.7   mig-worker-1         <none>           <none>
pod/web-7c7764cb88-7j2kf   1/1     Running   0          30s   10.244.0.5   mig-worker-1         <none>           <none>
pod/web-7c7764cb88-kb868   1/1     Running   0          30s   10.244.1.2   mig-controlplane-3   <none>           <none>
pod/web-7c7764cb88-sf4v8   1/1     Running   0          30s   10.244.3.2   mig-controlplane-1   <none>           <none>

NAME                                   STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE   VOLUMEMODE
persistentvolumeclaim/data-counter-0   Bound    pvc-5d9e1b77-f437-4ebf-a6b1-a1d0a04cb8e3   100Mi      RWO            local-path     <unset>                 29s   Filesystem
$ nohup ./probe.sh > probe.log 2>&1 &
$ tail -n 3 probe.log
12:54:50 ok web-7c7764cb88-sf4v8 via 10.5.0.2
12:54:52 ok web-7c7764cb88-sf4v8 via 10.5.0.2
12:54:53 ok web-7c7764cb88-sf4v8 via 10.5.0.2
$ kubectl -n demo exec counter-0 -- cat /data/count /data/log
7
12:54:47 started at 0
```

Recording: [mig-2-workload.cast](mig-2-workload.cast).

## Machine configuration compatibility checks

The configuration corpus checks whether existing configuration shapes still validate
with the HeimdallOS client and are accepted by a booted node. On 13 December 2026,
all ten synthetic fixtures passed against the published `v1.15.0-heimdall.1`
kernel and initramfs. These fixtures contain no customer data.

| Fixture | Configuration covered | Client validation and node acceptance |
| --- | --- | --- |
| `vip` | Virtual IP on a network interface | Passed |
| `bond` | Bond with two member interfaces | Passed |
| `vlan` | VLAN interface | Passed |
| `kubespan` | KubeSpan with explicit discovery settings | Passed |
| `custom-cni` | Custom CNI configuration | Passed |
| `encryption` | LUKS2 ephemeral-volume encryption settings | Passed |
| `extensions` | Extension service configuration | Passed |
| `json6902` | JSON6902 patch to the legacy document | Passed |
| `strategic-merge` | Strategic merge patch | Passed |
| `multi-document` | Hostname and resolver documents | Passed |

The [workflow](https://github.com/HeimdallOS/heimdall/pull/120)
builds the client, generates private test credentials, validates each fixture,
and applies it to a separate maintenance-mode QEMU node. It destroys that node
before testing the next fixture. A validation or API rejection fails the check.
The fixtures use the 1.13 configuration contract to cover legacy Kubernetes
fields, and include separate documents as well.

This is an acceptance check. It does not prove network failover, installation of
a CNI or extension image, encryption at rest, or Kubernetes readiness. The custom
CNI URL and extension service are synthetic. Client commands and ecosystem tools have separate live checks below.

The proposed workflow runs after successful PR unit checks for relevant
configuration, runtime, generator and corpus changes. It can also be started with
`workflow_dispatch`; the recorded result below came from a manual run, not a cron
trigger. The [report](/reports/2026-12-13-config-corpus/) lists every fixture and
links to the [live run](https://github.com/HeimdallOS/heimdall/actions/runs/49064541586).

![Configuration validation and acceptance on ten disposable nodes, at eight times speed](compat-corpus.gif)

Recording: [compat-corpus.cast](compat-corpus.cast).

## Client compatibility limits

The [client matrix report](/reports/2026-12-13-client-matrix/) records each
command against HeimdallOS `v1.15.0-heimdall.1`. The built HeimdallOS client
identifies source commit `f41d24350`. These command checks use the legacy 1.13
configuration contract; the ecosystem checks exercise each provider's generated
document format separately.

<!-- compatibility-table:start -->
| Check | Upstream 1.15.0-rc.0 → HeimdallOS | Upstream 1.14.8 → HeimdallOS | HeimdallOS client → upstream 1.15.0-rc.0 |
| --- | --- | --- | --- |
| `gen config` | Passed | Passed | Passed |
| `apply-config` | Passed | Passed | Passed |
| `bootstrap` | Passed | Passed | Passed |
| `health` | Passed | Passed | Passed |
| `version` | Passed | Passed | Passed |
| `etcd snapshot` | Passed | Passed | Passed |
| `logs` | Passed | Passed | Passed |
| `dmesg` | Passed | Passed | Passed |
| `reset --dry-run` | Unsupported | Unsupported | Passed |
| `upgrade-k8s` | Passed | Unsupported | Passed |
| `health` after Kubernetes upgrade | Passed | Not run | Passed |
| `upgrade` with the same OS release | Passed | Passed | Passed |
| `health` after OS reinstall | Passed | Passed | Passed |
<!-- compatibility-table:end -->

The upstream `v1.14.8` client generated and applied a configuration to
HeimdallOS `v1.15.0-heimdall.1`, bootstrapped the cluster, checked health, took an
etcd snapshot, and read logs and dmesg. Its Kubernetes upgrade command refused
the 1.15 server version before making changes. Use a client from the matching
minor version for `upgrade-k8s`; the upstream `v1.15.0-rc.0` client completed the
1.36.0 to 1.36.1 Kubernetes upgrade in the [recorded check](compat-upstream-same.cast).
The [initial session](compat-upstream-same-start.cast) records generation and
apply; bootstrap was retried when the installation became ready.
[Issue #123](https://github.com/HeimdallOS/heimdall/issues/123) tracks this
previous-minor restriction. Neither tested upstream client provides
`reset --dry-run`, so the matrix records that command as unsupported and never
substitutes a real reset. The [previous-minor recording](compat-upstream-previous.cast)
also confirms that reinstalling the same OS release through `upgrade` completed
and the cluster became healthy again.

The HeimdallOS client also completed all thirteen checks against upstream
`v1.15.0-rc.0`, including Kubernetes 1.36.0 to 1.36.1, a same-version OS
reinstall, and health after both operations. Its `reset --dry-run` reported the
single-node quorum risk and confirmed that nothing was changed.

![HeimdallOS client checking upstream Talos, at eight times speed](compat-heimdall-upstream.gif)

Recording: [HeimdallOS client against upstream Talos](compat-heimdall-upstream.cast).

## Ecosystem tools checked on the published release

On 13 December 2026, released ecosystem tools generated configurations that
HeimdallOS `v1.15.0-heimdall.1` accepted in disposable QEMU virtual machines.
Terraform also bootstrapped a Kubernetes cluster and completed its health check.
The [ecosystem report](/reports/2026-12-13-ecosystem/) links to each recording.

| Released tool | Live result | Scope |
| --- | --- | --- |
| `siderolabs/terraform-provider-talos` 0.13.0-beta.1, OpenTofu 1.13.11 | Passed | Generate, apply, bootstrap and cluster health on a pre-provisioned QEMU node |
| `talhelper` 3.1.17 | Passed with a version warning | Generate using the 1.14.8 contract, then run its generated apply command with the HeimdallOS client |
| `cozystack/talm` 0.36.0 | Passed | Render a full template offline, validate it and apply with talm |
| Cluster API 1.10.10; Talos bootstrap 0.6.13 and control-plane 0.5.14 | Passed the fallback | Controllers generated a machine configuration; a separate booted node accepted it |

The Terraform fixture uses `UnattendedInstallConfig` for its installer patch.
Adding the legacy `machine.install` field to the provider's generated documents
was rejected because the two installation formats conflict. The talhelper
release rejected the `v1.15.0-rc.0` generation contract, so its fixture pins
`v1.14.8` and retains the tool's compatibility warning.

The Cluster API check uses minimal infrastructure objects for an externally
provisioned node. It exercises the released bootstrap and control-plane
controllers; it does not claim that an infrastructure provider created or
managed the VM. Omni is outside this test matrix.

![Terraform creating and checking the cluster, at eight times speed](compat-terraform.gif)

Recordings: [Terraform](compat-terraform.cast), [talhelper](compat-talhelper.cast),
[talm](compat-talm.cast), [CAPI provider installation](compat-capi-init.cast),
[CAPI generation and apply](compat-capi.cast), and [CAPI objects](compat-capi-objects.cast).
Generated credentials and Terraform state are private and are removed after
each check. The disposable VM is deleted or recreated before the next case.

## Automatic checks and their current status

The [full-suite attempt](/reports/compatibility-pre-registration-49070807889/)
passed all ten corpus fixtures but stopped client and Terraform checks before
node readiness. Its CAPI attempt reached installed controllers, then failed
because the admission webhooks were not ready. The test infrastructure was
cleaned up. Shorter QEMU socket paths and explicit controller readiness waits
passed in the [dedicated workflow run](https://github.com/HeimdallOS/heimdall/actions/runs/49073214516).
The [next recorded attempt](/reports/compatibility-49074184120-2/) again passed
the corpus and all ecosystem checks, but bootstrap reached an etcd-not-ready
response. The follow-up adds bounded waits for installation, clock and etcd
readiness. A full successful automated client matrix is still pending.
These failures remain visible alongside the separate successful VM recordings.

The proposed `heimdall-compat.yaml` runs the full suite weekly at 07:17 UTC on
Sunday and after a tagged release workflow succeeds. Relevant PRs get the
corpus after their unit tests succeed. Manual dispatch selects `full`, `corpus`,
`clients`, `ecosystem`, or `capi`, plus a published OS release. These triggers
are defined in the compatibility branch; they become active on the default
branch when its code PRs merge. The manual checks do not rely on cron firing.

The site's `import-compatibility.yaml` checks completed dedicated-workflow runs
hourly and accepts a manual `run_id`. It proposes a report PR with the terminal
recording, tested version and command outcomes, then explicitly runs site
validation. It does not merge that PR. A manually tested all-skipped workflow
produced no report. Missing, interrupted or unsupported commands are never
inferred to have passed from the job status. Each report uses artifacts created
since the current run attempt started. If a rerun fails before recording commands,
the importer does not reuse a recording from an earlier attempt.

## Before you start

Check that the cluster is healthy and find the version of every node. Move to HeimdallOS from the Talos release that HeimdallOS is built on or from the one before it, the same rule that applies to a Talos upgrade: HeimdallOS v1.15 accepts nodes that run Talos v1.14.

```console
$ talosctl -n 10.5.0.2 health --control-plane-nodes 10.5.0.2,10.5.0.3,10.5.0.4 --worker-nodes 10.5.0.5
discovered nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.4" "10.5.0.5"]
waiting for etcd to be healthy: OK
...
waiting for all k8s nodes to report schedulable: OK
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4,10.5.0.5 version --short
Client:
Talos v1.14.8
Server:
	NODE:        10.5.0.3
	Tag:         v1.14.8
...
```

Take an etcd snapshot, so that you can restore the cluster if something goes wrong:

```console
$ talosctl -n 10.5.0.2 etcd snapshot etcd.snapshot
etcd snapshot saved to "etcd.snapshot" (2490400 bytes)
snapshot info: hash f4bfe7fb, revision 1094, total keys 491, total size 2490368
```

The migration recording uses upstream `talosctl` of the matching minor version from the [Talos releases](https://github.com/siderolabs/talos/releases), here v1.15.0-rc.0, because it knows the configuration format of v1.15:

```console
$ curl -fsSLo talosctl https://github.com/siderolabs/talos/releases/download/v1.15.0-rc.0/talosctl-linux-amd64
$ sudo install -m 0755 talosctl /usr/local/bin/talosctl
$ talosctl version --client --short
Client:
Talos v1.15.0-rc.0
```

On the test machine both clients were already downloaded, so the recording switches a link instead of running `curl`. Your `talosconfig` keeps working with the new client.

Recording: [mig-3-prepare.cast](mig-3-prepare.cast).

## Upgrade the control plane nodes one by one

Upgrade one control plane node, wait until the command returns, and check the node before you move to the next one. `talosctl upgrade` cordons and drains the node, writes the HeimdallOS installer to its disk, reboots it, waits until it is back and uncordons it:

```console
$ talosctl -n 10.5.0.2 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.2 upgrade image: ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.2: upgrade completed
mig-controlplane-1: node drained
WARNING: 10.5.0.2: server version 1.14.8 is older than client version 1.15.0-rc.0
watching nodes: [10.5.0.2]
    * 10.5.0.2: post check passed
mig-controlplane-1: node uncordoned
$ talosctl -n 10.5.0.2 version --short
Client:
Talos v1.15.0-rc.0
Server:
	NODE:        10.5.0.2
	Tag:         v1.15.0-dev.8
	SHA:         11b437f8
	Built:       
	Go version:  go1.27.5
	OS/Arch:     linux/amd64
	Enabled:     RBAC
$ talosctl -n 10.5.0.2 etcd members
NODE       ID                 HOSTNAME             PEER URLS               CLIENT URLS             LEARNER
10.5.0.2   19a849c57967af65   mig-controlplane-2   https://10.5.0.3:2380   https://10.5.0.3:2379   false
10.5.0.2   1bf4f487e5e9231b   mig-controlplane-3   https://10.5.0.4:2380   https://10.5.0.4:2379   false
10.5.0.2   c3d3020cf75b8728   mig-controlplane-1   https://10.5.0.2:2380   https://10.5.0.2:2379   false
$ kubectl get nodes -o wide
NAME                 STATUS   ROLES           AGE     VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION          CONTAINER-RUNTIME
mig-controlplane-1   Ready    control-plane   5m25s   v1.37.1   10.5.0.2      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)     containerd://2.3.8
mig-controlplane-2   Ready    control-plane   5m24s   v1.37.1   10.5.0.3      <none>        Talos (v1.14.8)              6.18.67-talos (amd64)   containerd://2.3.8
mig-controlplane-3   Ready    control-plane   5m28s   v1.37.1   10.5.0.4      <none>        Talos (v1.14.8)              6.18.67-talos (amd64)   containerd://2.3.8
mig-worker-1         Ready    <none>          5m29s   v1.37.1   10.5.0.5      <none>        Talos (v1.14.8)              6.18.67-talos (amd64)   containerd://2.3.8
$ kubectl -n demo get pods -o wide
NAME                   READY   STATUS    RESTARTS   AGE     IP           NODE                 NOMINATED NODE   READINESS GATES
counter-0              1/1     Running   0          4m14s   10.244.0.7   mig-worker-1         <none>           <none>
web-7c7764cb88-7j2kf   1/1     Running   0          4m15s   10.244.0.5   mig-worker-1         <none>           <none>
web-7c7764cb88-gvg62   1/1     Running   0          2m31s   10.244.5.2   mig-controlplane-2   <none>           <none>
web-7c7764cb88-kb868   1/1     Running   0          4m15s   10.244.1.2   mig-controlplane-3   <none>           <none>
$ ./probe-summary.sh probe.log
requests: 181, answered: 181, failed: 0
```

The node came back as HeimdallOS v1.15.0-dev.8 with a new kernel and the same etcd member ID, and etcd still has three members. The `web` replica that ran on the node was evicted during the drain and started again on `mig-controlplane-2`, and the probe saw no failed request. The upgrade of this node took three and a half minutes, most of it the reboot. The warning only says that the node ran an older version than the client when the command started, which is what you expect in the middle of an upgrade.

![Upgrading the first control plane node, played at three times the real speed](upgrade-cp1.gif)

The other two control plane nodes took the same steps and the same time. Recordings: [mig-4-upgrade-cp1.cast](mig-4-upgrade-cp1.cast), [mig-4-upgrade-cp2.cast](mig-4-upgrade-cp2.cast), [mig-4-upgrade-cp3.cast](mig-4-upgrade-cp3.cast).

```console
$ talosctl -n 10.5.0.3 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
...
$ talosctl -n 10.5.0.4 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
...
$ ./probe-summary.sh probe.log
requests: 552, answered: 552, failed: 0
```

## Upgrade the workers

Upgrade the workers the same way, one at a time, or a few at a time if your workloads can lose that many nodes:

```console
$ talosctl -n 10.5.0.5 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.5 upgrade image: ghcr.io/heimdallos/installer:v1.15.0-dev.8
10.5.0.5: upgrade completed
mig-worker-1: node drained
WARNING: 10.5.0.5: server version 1.14.8 is older than client version 1.15.0-rc.0
watching nodes: [10.5.0.5]
    * 10.5.0.5: post check passed
mig-worker-1: node uncordoned
$ kubectl get nodes -o wide
NAME                 STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION        CONTAINER-RUNTIME
mig-controlplane-1   Ready    control-plane   14m   v1.37.1   10.5.0.2      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
mig-controlplane-2   Ready    control-plane   14m   v1.37.1   10.5.0.3      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
mig-controlplane-3   Ready    control-plane   14m   v1.37.1   10.5.0.4      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
mig-worker-1         Ready    <none>          14m   v1.37.1   10.5.0.5      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
$ kubectl -n demo get pods -o wide
NAME                   READY   STATUS    RESTARTS   AGE     IP           NODE                 NOMINATED NODE   READINESS GATES
counter-0              0/1     Pending   0          95s     <none>       mig-worker-1         <none>           <none>
web-7c7764cb88-67r4x   1/1     Running   0          2m8s    10.244.1.4   mig-controlplane-3   <none>           <none>
web-7c7764cb88-dzr2c   1/1     Running   0          8m20s   10.244.3.3   mig-controlplane-1   <none>           <none>
web-7c7764cb88-gdwbt   1/1     Running   0          5m11s   10.244.5.3   mig-controlplane-2   <none>           <none>
$ ./probe-summary.sh probe.log
requests: 692, answered: 692, failed: 0
```

All four nodes run HeimdallOS. The `counter` pod is the one workload that stopped: its volume is on the worker's disk, so it waited for the worker to come back and was still starting when the command above ran. The `web` replicas had already moved to the control plane nodes, and the probe kept getting answers.

![Upgrading the worker, played at three times the real speed](upgrade-worker.gif)

Recording: [mig-4-upgrade-worker.cast](mig-4-upgrade-worker.cast).

## Check the cluster after the move

Run the health check again and look at the cluster from the worker. The run did this six seconds after the worker upgrade:

```console
$ talosctl -n 10.5.0.2 health --control-plane-nodes 10.5.0.2,10.5.0.3,10.5.0.4 --worker-nodes 10.5.0.5
discovered nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.4" "10.5.0.5"]
waiting for etcd to be healthy: OK
...
waiting for all k8s nodes to report schedulable: OK
$ talosctl -n 10.5.0.5 get members
NODE       NAMESPACE   TYPE     ID                   VERSION   HOSTNAME             MACHINE TYPE   OS                           ADDRESSES
10.5.0.5   cluster     Member   mig-controlplane-1   1         mig-controlplane-1   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.2","fdf5:94b1:aa4:bf02:6cbf:84ff:fe9d:320e"]
10.5.0.5   cluster     Member   mig-controlplane-2   1         mig-controlplane-2   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.3","fdf5:94b1:aa4:bf02:c95:4ff:fe29:e4a1"]
10.5.0.5   cluster     Member   mig-controlplane-3   1         mig-controlplane-3   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.4","fdf5:94b1:aa4:bf02:45a:baff:fe57:5b6b"]
10.5.0.5   cluster     Member   mig-worker-1         2         mig-worker-1         worker         HeimdallOS (v1.15.0-dev.8)   ["10.5.0.5","fdf5:94b1:aa4:bf02:f476:a2ff:fedd:1b28"]
$ talosctl -n 10.5.0.5 get discoveryconfigs -o jsonpath={.spec.serviceEndpoints}
[
    {
        "endpoint": "discovery.talos.dev:443",
        "insecure": false,
        "name": "default"
    }
]
```

The health check passes, and every member reports HeimdallOS. The discovery endpoint is still `discovery.talos.dev`, because the Talos v1.14.8 generator wrote it into the machine configuration and HeimdallOS keeps every endpoint that a configuration names; it only stopped falling back to that service when a configuration names no endpoint. The next section moves discovery into the cluster.

Six seconds after its reboot, the worker had not finished starting: its KubeSpan connections were still in the `unknown` state and the `counter` pod was being created, so the recording shows those two checks before they settled. Nine minutes later, after the discovery switch below, every KubeSpan connection was `up` and the counter was running again:

```console
$ kubectl -n demo exec counter-0 -- cat /data/count /data/log
1171
12:54:47 started at 0
13:08:00 started at 653
```

The log of the counter has two start lines. The pod first started at 12:54:47 with an empty volume. When the worker was drained, the counter stood at 653, and when the pod started again on the upgraded worker at 13:08:00, it read 653 from the volume and continued from there. The data on the worker's disk survived the change of the operating system, and the application was down for the two minutes and twenty seconds that the worker needed to drain, reboot and start the pod again. An application with replicas on several nodes, like `web`, does not stop at all.

Recording: [mig-5-check.cast](mig-5-check.cast).

## Switch discovery to the cluster itself

A migrated cluster keeps sending its member list to `discovery.talos.dev`. To stop that, run the discovery service inside the cluster with the [in-cluster recipe](https://github.com/HeimdallOS/discovery-service/blob/main/docs/talos-in-cluster.md) of HeimdallOS/discovery-service. The recipe runs the server as a static pod on every control plane node, gives it a certificate from a CA of its own, and points every node at all control plane nodes, so the cluster keeps its member list and its KubeSpan mesh while one control plane node is down.

On a running cluster with KubeSpan, the order of the steps matters. The static pod can start only after a reboot, because the node writes the certificate files from the machine configuration during boot. If the patch replaces the old endpoint at once, the patched nodes lose every KubeSpan peer until they reboot, and requests between nodes time out; our first attempt failed this way, as [issue #54](https://github.com/HeimdallOS/heimdall/issues/54) describes. Keep the old service as a second endpoint until the new instances answer, and remove it at the end.

Generate the patches with the addresses of the control plane nodes, and write a small patch that keeps the old service under the name `hosted`:

```console
$ git clone -q --depth 1 https://github.com/HeimdallOS/discovery-service.git
$ OUT_DIR=discovery-tls discovery-service/deploy/talos/gen-patches.sh 10.5.0.2 10.5.0.3 10.5.0.4
Creating a new CA in discovery-tls/ca.crt
Issuing a server certificate for IP:10.5.0.2,IP:10.5.0.3,IP:10.5.0.4
Certificate request self-signature ok
subject=CN=discovery-service
Wrote discovery-tls/controlplane-patch.yaml and discovery-tls/worker-patch.yaml
Keep discovery-tls/ca.key private: it signs the certificates that every node trusts.
$ cat > keep-hosted.yaml <<'EOF'
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: hosted
endpoint: https://discovery.talos.dev/
EOF
```

Apply both patches to every node. From now on the nodes register with the old service and with the three new endpoints, which do not answer yet:

```console
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4 patch mc --patch @discovery-tls/controlplane-patch.yaml --patch @keep-hosted.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
WARNING: .machine.files is deprecated; use dedicated configuration documents instead
Applied configuration without a reboot
...
$ talosctl -n 10.5.0.5 patch mc --patch @discovery-tls/worker-patch.yaml --patch @keep-hosted.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

The warning refers to `machine.files`, which the recipe uses to write the certificate and which still works in v1.15. Reboot the control plane nodes one at a time, then check that a discovery service runs on each of them and holds the records of the nodes:

```console
$ talosctl -n 10.5.0.2 reboot
watching nodes: [10.5.0.2]
    * 10.5.0.2: post check passed
$ talosctl -n 10.5.0.3 reboot
...
$ talosctl -n 10.5.0.4 reboot
...
$ kubectl -n kube-system get pods -l app.kubernetes.io/name=discovery-service -o wide
NAME                                   READY   STATUS    RESTARTS   AGE     IP         NODE                 NOMINATED NODE   READINESS GATES
discovery-service-mig-controlplane-1   1/1     Running   0          5m47s   10.5.0.2   mig-controlplane-1   <none>           <none>
discovery-service-mig-controlplane-2   1/1     Running   0          3m20s   10.5.0.3   mig-controlplane-2   <none>           <none>
discovery-service-mig-controlplane-3   1/1     Running   0          35s     10.5.0.4   mig-controlplane-3   <none>           <none>
$ for ip in 10.5.0.2 10.5.0.3 10.5.0.4; do echo "$ip $(curl -s http://$ip:2122/metrics | grep -E "^discovery_(affiliates|watchers) " | tr "\n" " ")"; done
10.5.0.2 discovery_affiliates 4 discovery_watchers 4
10.5.0.3 discovery_affiliates 4 discovery_watchers 4
10.5.0.4 discovery_affiliates 3 discovery_watchers 3
```

The instance on the third node had started 35 seconds earlier and had not heard from every node yet. Now remove the old service from every node:

```console
$ cat > drop-hosted.yaml <<'EOF'
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: hosted
$patch: delete
EOF
$ talosctl -n 10.5.0.2,10.5.0.3,10.5.0.4,10.5.0.5 patch mc --patch @drop-hosted.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
...
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

A minute later the worker used only the three endpoints in the cluster. Its records of the other nodes came from the discovery service, as the `service/` prefix of their IDs shows, all its KubeSpan connections were up, and every instance held the records of all four nodes:

```console
$ talosctl -n 10.5.0.5 get discoveryconfigs -o jsonpath={.spec.serviceEndpoints}
[
    {
        "endpoint": "10.5.0.2:3000",
        "insecure": false,
        "name": "default"
    },
    {
        "endpoint": "10.5.0.3:3000",
        "insecure": false,
        "name": "control-plane-2"
    },
    {
        "endpoint": "10.5.0.4:3000",
        "insecure": false,
        "name": "control-plane-3"
    }
]
$ talosctl -n 10.5.0.5 get affiliates --namespace cluster-raw
NODE       NAMESPACE     TYPE        ID                                                     VERSION   HOSTNAME             MACHINE TYPE   ADDRESSES
10.5.0.5   cluster-raw   Affiliate   service/GH1iFTpjz7ffAEyE3GTG06VmHNxNapx0O2ZsJ1ZKkLD    36        mig-controlplane-1   controlplane   ["10.5.0.2",...]
10.5.0.5   cluster-raw   Affiliate   service/LVUWesonKnxMyBikytpzPA0rp2iMjS8188LnqvAZWQJ    159       mig-controlplane-2   controlplane   ["10.5.0.3",...]
10.5.0.5   cluster-raw   Affiliate   service/Oe2G9NfK7VfexHIenMuXM7XlfljK4m4CX8m15mw4CDBA   7         mig-controlplane-3   controlplane   ["10.5.0.4",...]
$ talosctl -n 10.5.0.5 get kubespanpeerstatuses
NODE       NAMESPACE   TYPE                 ID                                             VERSION   LABEL                ENDPOINT         STATE   RX        TX
10.5.0.5   kubespan    KubeSpanPeerStatus   I/Loa+vi90rALoZRlK/xPRD9/MyzLeNb4dOqXrHfVns=   22        mig-controlplane-3   10.5.0.4:51820   up      1100784   421444
10.5.0.5   kubespan    KubeSpanPeerStatus   ZWWvdows1pCcE//ForLC1vwWE8BFX6CTrR5cP5mW8EE=   26        mig-controlplane-1   10.5.0.2:51820   up      7855568   3735508
10.5.0.5   kubespan    KubeSpanPeerStatus   qypeL9FkBqttNl5nFkZ1a+c+DaDmbYNf5WaSxZQaUyQ=   15        mig-controlplane-2   10.5.0.3:51820   up      4816376   2421060
$ for ip in 10.5.0.2 10.5.0.3 10.5.0.4; do echo "$ip $(curl -s http://$ip:2122/metrics | grep -E "^discovery_(affiliates|watchers) " | tr "\n" " ")"; done
10.5.0.2 discovery_affiliates 4 discovery_watchers 4
10.5.0.3 discovery_affiliates 4 discovery_watchers 4
10.5.0.4 discovery_affiliates 4 discovery_watchers 4
$ ./probe-summary.sh probe.log
requests: 1189, answered: 1189, failed: 0
```

The probe still had no failed request after the three reboots.

![Switching discovery into the cluster, played at four times the real speed](discovery.gif)

Recordings: [mig-6-discovery.cast](mig-6-discovery.cast), [mig-6-verify.cast](mig-6-verify.cast).

## Go back to Talos

Moving back to Talos is the same operation in the other direction: upgrade a node to the Talos installer image of the version you came from. The run moved one control plane node back to Talos v1.14.8, with the installer from the Image Factory that `talosctl cluster create` had used for the original cluster. The long hexadecimal part is the ID of an image without extensions; use the schematic ID that your nodes ran before the move.

```console
$ talosctl -n 10.5.0.4 upgrade --image factory.talos.dev/metal-installer/376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba:v1.14.8
10.5.0.4 upgrade image: factory.talos.dev/metal-installer/376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba:v1.14.8
10.5.0.4: upgrade completed
mig-controlplane-3: node drained
watching nodes: [10.5.0.4]
    * 10.5.0.4: post check passed
mig-controlplane-3: node uncordoned
$ talosctl -n 10.5.0.4 version --short
Client:
Talos v1.15.0-rc.0
Server:
	NODE:        10.5.0.4
	Tag:         v1.14.8
...
$ kubectl get nodes -o wide
NAME                 STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION          CONTAINER-RUNTIME
mig-controlplane-1   Ready    control-plane   26m   v1.37.1   10.5.0.2      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)     containerd://2.3.8
mig-controlplane-2   Ready    control-plane   26m   v1.37.1   10.5.0.3      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)     containerd://2.3.8
mig-controlplane-3   Ready    control-plane   26m   v1.37.1   10.5.0.4      <none>        Talos (v1.14.8)              6.18.67-talos (amd64)   containerd://2.3.8
mig-worker-1         Ready    <none>          26m   v1.37.1   10.5.0.5      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)     containerd://2.3.8
$ talosctl -n 10.5.0.2 etcd members
NODE       ID                 HOSTNAME             PEER URLS               CLIENT URLS             LEARNER
10.5.0.2   19a849c57967af65   mig-controlplane-2   https://10.5.0.3:2380   https://10.5.0.3:2379   false
10.5.0.2   1bf4f487e5e9231b   mig-controlplane-3   https://10.5.0.4:2380   https://10.5.0.4:2379   false
10.5.0.2   c3d3020cf75b8728   mig-controlplane-1   https://10.5.0.2:2380   https://10.5.0.2:2379   false
$ kubectl -n kube-system get pods -l app.kubernetes.io/name=discovery-service -o wide
NAME                                   READY   STATUS    RESTARTS   AGE     IP         NODE                 NOMINATED NODE   READINESS GATES
discovery-service-mig-controlplane-1   1/1     Running   0          9m47s   10.5.0.2   mig-controlplane-1   <none>           <none>
discovery-service-mig-controlplane-2   1/1     Running   0          7m20s   10.5.0.3   mig-controlplane-2   <none>           <none>
discovery-service-mig-controlplane-3   1/1     Running   0          16s     10.5.0.4   mig-controlplane-3   <none>           <none>
```

The node runs Talos v1.14.8 again with its old kernel, and it is still the same etcd member. The discovery service runs on it as well, because the recipe uses only configuration documents that Talos v1.14 understands, so a cluster with nodes of both systems keeps one discovery setup.

Right after the upgrade, `talosctl` could not reach the node through the other nodes for a short while, and the recording shows two such timeouts. They went away when the node had rebuilt its KubeSpan connections. A minute later the node listed every member and had a KubeSpan connection up to each of them, and the probe still had no failed request:

```console
$ talosctl -n 10.5.0.4 get members
NODE       NAMESPACE   TYPE     ID                   VERSION   HOSTNAME             MACHINE TYPE   OS                           ADDRESSES
10.5.0.4   cluster     Member   mig-controlplane-1   1         mig-controlplane-1   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.2",...]
10.5.0.4   cluster     Member   mig-controlplane-2   1         mig-controlplane-2   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.3",...]
10.5.0.4   cluster     Member   mig-controlplane-3   3         mig-controlplane-3   controlplane   Talos (v1.14.8)              ["10.5.0.4",...]
10.5.0.4   cluster     Member   mig-worker-1         1         mig-worker-1         worker         HeimdallOS (v1.15.0-dev.8)   ["10.5.0.5",...]
$ talosctl -n 10.5.0.4 get kubespanpeerstatuses
NODE       NAMESPACE   TYPE                 ID                                             VERSION   LABEL                ENDPOINT         STATE   RX         TX
10.5.0.4   kubespan    KubeSpanPeerStatus   M66hIuVSfKKdTkROjfLWGJlZYF/nfsFkCWSB6WSaiHk=   3         mig-worker-1         10.5.0.5:51820   up      1068       900
10.5.0.4   kubespan    KubeSpanPeerStatus   ZWWvdows1pCcE//ForLC1vwWE8BFX6CTrR5cP5mW8EE=   3         mig-controlplane-1   10.5.0.2:51820   up      24211816   353324
10.5.0.4   kubespan    KubeSpanPeerStatus   qypeL9FkBqttNl5nFkZ1a+c+DaDmbYNf5WaSxZQaUyQ=   3         mig-controlplane-2   10.5.0.3:51820   up      1465748    1418288
$ ./probe-summary.sh probe.log
requests: 1390, answered: 1390, failed: 0
```

To move the whole cluster back, upgrade the other nodes the same way, one at a time. The in-cluster discovery service keeps working on Talos, so you can keep it after the move back.

![Moving a control plane node back to Talos, played at three times the real speed](back.gif)

Recordings: [mig-7-back.cast](mig-7-back.cast), [mig-7-after.cast](mig-7-after.cast).

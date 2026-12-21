---
title: Create your first cluster
description: Start a Kubernetes cluster of two QEMU virtual machines running HeimdallOS on one Linux host, with talosctl from the Talos releases.
weight: 10
verified: v1.15.0-dev.8, 2026-12-11
---
In this tutorial you start a small Kubernetes cluster on one Linux machine: one control plane node and one worker, each running HeimdallOS in its own QEMU virtual machine. `talosctl` creates the virtual machines, boots them from the HeimdallOS boot images, generates their configuration, bootstraps etcd and waits until Kubernetes is ready. On our test machine this took four and a half minutes, and downloading the files took one more.

!!! note "Which version this page uses"
    This page was recorded on HeimdallOS v1.15.0-dev.8, a test build of the release workflow made from commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff). Its boot images are an artifact of that [workflow run](https://github.com/HeimdallOS/heimdall/actions/runs/48755981729), and its images in `ghcr.io/heimdallos` are not public, so the test machine pulled them through a registry mirror that holds a GitHub token. The tutorial will be recorded again on v1.15.0-heimdall.1, the first release, whose files and images anyone can download.

Every command and every output on this page comes from one run on 11 December 2026. The recordings below the steps are that run; you can download the `.cast` files and replay them with `asciinema play`.

## What you need

You need a Linux machine with an x86-64 processor, hardware virtualization (the `/dev/kvm` device), root access through `sudo`, and at least 4 GB of free memory, because each of the two virtual machines gets 2 GB. We ran the tutorial on Ubuntu 26.04 in a virtual machine with 8 vCPUs and 16 GB of memory, with nested virtualization enabled.

You also need QEMU to run the virtual machines and `curl` to download files. Our test machine had the Ubuntu packages `qemu-system-x86`, `qemu-utils`, `ovmf` and `curl`, and its user was a member of the `kvm` group. The GitHub CLI `gh` downloads the files of the test build; with a published release you download them with `curl` from the release page instead.

## Download talosctl, kubectl and the boot images

Every HeimdallOS release since v1.15.0-heimdall.2 has `talosctl` for Linux and macOS among its files, and that client asks for confirmation before `reset` and `wipe` and refuses a reset that would break etcd quorum. HeimdallOS keeps the Talos API, so `talosctl` from the [Talos releases](https://github.com/siderolabs/talos/releases) of the same minor version also manages HeimdallOS nodes. This tutorial was recorded with the Talos client v1.15.0-rc.0. Download it together with `kubectl` for Kubernetes v1.38.0-rc.0, the version that this `talosctl` installs by default:

```console
$ curl -fsSLo talosctl https://github.com/siderolabs/talos/releases/download/v1.15.0-rc.0/talosctl-linux-amd64
$ sudo install -m 0755 talosctl /usr/local/bin/talosctl
$ curl -fsSLo kubectl https://dl.k8s.io/release/v1.38.0-rc.0/bin/linux/amd64/kubectl
$ sudo install -m 0755 kubectl /usr/local/bin/kubectl
```

Download the files of the HeimdallOS build and check them against the checksums that the release workflow wrote and signed. The virtual machines boot from `vmlinuz-amd64` and `initramfs-amd64.xz`, which `talosctl` passes to QEMU directly, and `images.txt` names the installer image that each node writes to its disk:

```console
$ gh run download 48755981729 --repo HeimdallOS/heimdall --name release-files --dir heimdallos
$ cd heimdallos
$ sha256sum --check --ignore-missing sha256sum.txt
vmlinuz-amd64: OK
initramfs-amd64.xz: OK
metal-amd64.iso: OK
metal-amd64.raw.zst: OK
heimdall-amd64.spdx.json: OK
images.txt: OK
$ cat images.txt
ghcr.io/heimdallos/installer:v1.15.0-dev.8@sha256:aaaff34324c123c76951054447a05599be65f73ed0222c05d7b6bb587f6fa3b5
ghcr.io/heimdallos/installer-base:v1.15.0-dev.8@sha256:a9f3f7a0b08a11f69be55b1e0dabac808e1cd05e4dda26a2ff8075fa06440045
ghcr.io/heimdallos/imager:v1.15.0-dev.8@sha256:77c3f112dab57e881faeb1b26cea08099330462ed2c66444dc9b7dc81ac3ca6c
```

## Keep the cluster away from the hosted discovery service

`talosctl` from the Talos releases writes `discovery.talos.dev`, a discovery service that Sidero Labs hosts, into every configuration it generates. Nodes use a discovery service to find each other, and a cluster that uses this one sends its cluster ID and the addresses of its nodes to a service on the internet. HeimdallOS does not fall back to that service by itself, but it keeps every endpoint that a configuration names. To start a cluster that contacts no outside service, delete the document with a configuration patch:

```console
$ cat > no-hosted-discovery.yaml <<'EOF'
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: default
$patch: delete
EOF
```

[Issue #53](https://github.com/HeimdallOS/heimdall/issues/53) tracks a default that needs no patch, and the [migration guide](/docs/how-to/move-from-talos/#switch-discovery-to-the-cluster-itself) shows how to run a discovery service inside the cluster.

Recording: [download.cast](download.cast).

## Create the cluster

`talosctl cluster create dev` starts a cluster of QEMU virtual machines. It needs root, because it creates a network bridge and tap devices for the virtual machines; `--preserve-env=HOME` keeps the cluster state and the client configuration in your own home directory.

```console
$ sudo --preserve-env=HOME talosctl cluster create dev --name first --controlplanes 1 --workers 1 \
    --vmlinuz-path vmlinuz-amd64 --initrd-path initramfs-amd64.xz \
    --install-image ghcr.io/heimdallos/installer:v1.15.0-dev.8 \
    --config-patch @no-hosted-discovery.yaml \
    --registry-mirror ghcr.io=http://10.5.0.1:5000 \
    --with-uefi=false
generating PKI and tokens
creating state directory in "/home/demo/.talos/clusters/first"
creating network first
creating load balancer
creating dnsd
creating controlplane nodes
creating dhcpd
creating worker nodes
waiting for Talos API (to bootstrap the cluster)
bootstrapping cluster
waiting for etcd to be healthy: OK
...
waiting for all control plane static pods to be running: OK
waiting for all control plane components to be ready: OK
waiting for all k8s nodes to report ready: OK
waiting for kube-proxy to report ready: OK
waiting for coredns to report ready: OK
waiting for all k8s nodes to report schedulable: OK

merging kubeconfig into "/home/demo/.kube/config"
PROVISIONER           qemu
NAME                  first
NETWORK NAME          first
NETWORK CIDR          10.5.0.0/24
NETWORK GATEWAY       10.5.0.1
NETWORK MTU           1500
KUBERNETES ENDPOINT   https://10.5.0.1:6443

NODES:

NAME                   TYPE           IP         CPU    RAM      DISK
first-controlplane-1   controlplane   10.5.0.2   2.00   2.1 GB   6.4 GB
first-worker-1         worker         10.5.0.3   2.00   2.1 GB   6.4 GB
```

The flags do the following:

- `--vmlinuz-path` and `--initrd-path` point at the HeimdallOS boot images you downloaded.
- `--install-image` is the image that each node writes to its disk on first boot. Without it, `talosctl` from the Talos releases installs Talos Linux.
- `--config-patch` applies the patch that removes the hosted discovery service.
- `--registry-mirror` sends the nodes' requests for `ghcr.io` to the mirror on our test machine, because the images of the test build are private. Leave it out for a published release.
- `--with-uefi=false` boots the virtual machines with BIOS instead of UEFI firmware. Our test machine is itself a virtual machine, and under nested virtualization the UEFI firmware took more than five minutes to start in earlier runs, so the cluster creation timed out. On a physical machine you can leave the flag out.

While the nodes boot, `talosctl` checks the cluster step by step, from etcd to CoreDNS, and prints each check when it passes. Then it adds the cluster to `~/.kube/config` and prints the addresses of the nodes: the control plane node is `10.5.0.2` and the worker is `10.5.0.3`.

![Creating the cluster and checking it, played at three times the real speed](cluster.gif)

Recording: [cluster.cast](cluster.cast).

## Check the cluster

`talosctl cluster create` ran as root, so the files it wrote in your home directory belong to root. Give them back to your user before you run any other command:

```console
$ sudo chown -R $USER: ~/.talos ~/.kube
```

Ask the control plane node for its version. The client is `talosctl` from the Talos releases; the server is HeimdallOS on the node:

```console
$ talosctl --nodes 10.5.0.2 version
Client:
	Tag:         v1.15.0-rc.0
	SHA:         0589c176
	Built:       
	Go version:  go1.27.5
	OS/Arch:     linux/amd64
Server:
	NODE:        10.5.0.2
	Tag:         v1.15.0-dev.8
	SHA:         11b437f8
	Built:       
	Go version:  go1.27.5
	OS/Arch:     linux/amd64
	Enabled:     RBAC
```

Check that the node has no discovery service, and look at the cluster members:

```console
$ talosctl --nodes 10.5.0.2 get discoveryconfigs -o jsonpath={.spec.serviceEndpoints}
WARNING: 10.5.0.2: server version 1.15.0-dev.8 is older than client version 1.15.0-rc.0
[]
$ talosctl --nodes 10.5.0.2 get members
WARNING: 10.5.0.2: server version 1.15.0-dev.8 is older than client version 1.15.0-rc.0
NODE   NAMESPACE   TYPE   ID   VERSION   HOSTNAME   MACHINE TYPE   OS   ADDRESSES
```

The list of endpoints is empty, so the node talks to no discovery service, and for the same reason the member list is empty: `talosctl get members` shows what the nodes learn through discovery. Kubernetes does not need it, and the cluster works without it. You need discovery for KubeSpan, the encrypted mesh between nodes, and for the member list; the [migration guide](/docs/how-to/move-from-talos/#switch-discovery-to-the-cluster-itself) shows how to run the discovery service inside the cluster. The warning appears because `talosctl` compares the version strings, and `dev.8` sorts before `rc.0`; it does not affect any command.

Kubernetes sees both nodes as ready, and both run HeimdallOS:

```console
$ kubectl get nodes -o wide
NAME                   STATUS   ROLES           AGE   VERSION        INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                     KERNEL-VERSION        CONTAINER-RUNTIME
first-controlplane-1   Ready    control-plane   47s   v1.38.0-rc.0   10.5.0.2      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
first-worker-1         Ready    <none>          60s   v1.38.0-rc.0   10.5.0.3      <none>        HeimdallOS (v1.15.0-dev.8)   7.3.8-talos (amd64)   containerd://2.3.8
$ kubectl get pods -A
NAMESPACE     NAME                                           READY   STATUS    RESTARTS   AGE
kube-system   coredns-55bf4867fd-998lj                       1/1     Running   0          61s
kube-system   coredns-55bf4867fd-pf2wq                       1/1     Running   0          61s
kube-system   kube-apiserver-first-controlplane-1            1/1     Running   0          32s
kube-system   kube-controller-manager-first-controlplane-1   1/1     Running   0          32s
kube-system   kube-flannel-4jrtc                             1/1     Running   0          47s
kube-system   kube-flannel-pwjzr                             1/1     Running   0          60s
kube-system   kube-proxy-pcrkt                               1/1     Running   0          47s
kube-system   kube-proxy-r86lg                               1/1     Running   0          60s
kube-system   kube-scheduler-first-controlplane-1            1/1     Running   0          32s
```

![The terminal after the checks: both nodes run HeimdallOS and all system pods are Running](cluster-ready.png)

The control plane runs as static pods on the control plane node, Flannel connects the pods of the two nodes, and CoreDNS answers DNS queries inside the cluster.

Recording: [check.cast](check.cast).

## Remove the cluster

When you are done, stop the virtual machines and delete everything the cluster created:

```console
$ sudo --preserve-env=HOME talosctl cluster destroy --name first
stopping VMs
stopping VM first-worker-1
stopping VM first-controlplane-1
removing dhcpd
removing image cache
removing virtiofsd
removing dnsd
removing load balancer
removing kms
removing bgp
removing NFS server
removing lldp
removing network
removing siderolink agent
removing state directory
removing json logs
```

![Removing the cluster](destroy.gif)

Recording: [destroy.cast](destroy.cast).

## What to read next

[Move a cluster from Talos to HeimdallOS](/docs/how-to/move-from-talos/) upgrades a running Talos cluster node by node. The [reference](/docs/reference/) lists every `talosctl` command and every machine configuration field, [Why HeimdallOS](/docs/explanation/why-heimdallos/) explains what HeimdallOS changes compared with Talos Linux, and the [test reports](/reports/) show what was tested for each version.

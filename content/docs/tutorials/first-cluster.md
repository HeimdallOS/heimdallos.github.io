---
title: Create your first cluster
description: Build talosctl from the HeimdallOS source and start a Kubernetes cluster of two QEMU virtual machines on one Linux host.
weight: 10
---
In this tutorial you start a small Kubernetes cluster on one Linux machine: one control plane node and one worker, each running in its own QEMU virtual machine. `talosctl` creates the virtual machines, boots them, generates their configuration, bootstraps etcd and waits until Kubernetes is ready. On our test machine this took about six minutes, and building `talosctl` from source took another fifteen.

!!! note "Which images this page uses"
    HeimdallOS has not published its first release yet. Until it does, this tutorial uses `talosctl` built from the `main` branch of [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) (commit [8286834](https://github.com/HeimdallOS/heimdall/commit/8286834)) and the boot images of Talos Linux v1.14.8, which the first HeimdallOS release is planned to be compatible with. The tutorial will be recorded again on the first HeimdallOS release, with HeimdallOS images.

Every command and every output on this page comes from one run on 11 December 2026. The recordings below each step are that run; you can download the `.cast` files and replay them with `asciinema play`.

## What you need

You need a Linux machine with an x86-64 processor, hardware virtualization (the `/dev/kvm` device), root access through `sudo`, and at least 4 GB of free memory, because each of the two virtual machines gets 2 GB. We ran the tutorial on Ubuntu 26.04 in a virtual machine with 6 vCPUs and 12 GB of memory, with nested virtualization enabled.

You also need QEMU, Docker with Buildx for the build, `make`, `git` and `curl`. Our test machine was created with the Ubuntu packages `qemu-system-x86`, `qemu-utils`, `ovmf`, `docker.io`, `docker-buildx`, `make`, `git` and `curl`, and its user was a member of the `docker` and `kvm` groups.

## Build talosctl

`talosctl` is the command-line client that creates the cluster and talks to its nodes. Clone the HeimdallOS repository and build it with `make talosctl`. The build runs in containers through Docker Buildx, so the only build tools you need on the host are Docker and `make`.

```console
$ git clone --depth 1 https://github.com/HeimdallOS/heimdall.git
Cloning into 'heimdall'...
...
$ cd heimdall
$ git log -1 --format='%h %s'
8286834 feat(talosctl): confirm reset and wipe, refuse resets which break etcd quorum (#26)
$ make talosctl
...
 => [talosctl-linux-amd64-build 2/4] RUN --mount=type=cache,target=/.cache,id=talos/.cache GOOS=linux  250.5s
 => [talosctl-linux-amd64-build 3/4] RUN chmod +x /talosctl-linux-amd64                                 22.1s
 => [talosctl-linux-amd64-build 4/4] RUN touch --date="@1796949470" /talosctl-linux-amd64                3.9s
 => exporting to client directory                                                                        0.6s
 => => copying files 158.95MB                                                                            0.6s
...
$ sudo install -m 0755 _out/talosctl-linux-amd64 /usr/local/bin/talosctl
$ talosctl version --client
Client:
	Tag:         8286834
	SHA:         8286834d
	Built:       
	Go version:  go1.27.5
	OS/Arch:     linux/amd64
```

The first build downloads the build images and the Go modules, which is most of the fifteen minutes. A build that is not made from a release tag reports the commit as its version, here `8286834`.

![Building talosctl, played at 25 times the real speed](build.gif)

Recording: [build.cast](build.cast).

## Download the boot images and kubectl

The virtual machines boot from a Linux kernel and an initramfs, which `talosctl` passes to QEMU directly. Download both from the v1.14.8 release, together with `kubectl` for Kubernetes v1.37.1, the version that Talos v1.14.8 runs:

```console
$ curl -fsSLo kubectl https://dl.k8s.io/release/v1.37.1/bin/linux/amd64/kubectl && sudo install -m 0755 kubectl /usr/local/bin/kubectl
$ curl -fsSLO https://github.com/siderolabs/talos/releases/download/v1.14.8/vmlinuz-amd64
$ curl -fsSLO https://github.com/siderolabs/talos/releases/download/v1.14.8/initramfs-amd64.xz
$ ls -lh vmlinuz-amd64 initramfs-amd64.xz
-rw-rw-r-- 1 demo demo 93M Dec 11 05:35 initramfs-amd64.xz
-rw-rw-r-- 1 demo demo 19M Dec 11 05:35 vmlinuz-amd64
```

## Create the cluster

`talosctl cluster create dev` starts a cluster of QEMU virtual machines. It needs root, because it creates a network bridge and tap devices for the virtual machines; `--preserve-env=HOME` keeps the cluster state and the client configuration in your own home directory.

```console
$ sudo --preserve-env=HOME talosctl cluster create dev --name first --controlplanes 1 --workers 1 \
    --talos-version v1.14.8 --kubernetes-version 1.37.1 \
    --vmlinuz-path vmlinuz-amd64 --initrd-path initramfs-amd64.xz \
    --install-image factory.talos.dev/metal-installer/376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba:v1.14.8 \
    --cni-bundle-url https://github.com/siderolabs/talos/releases/download/v1.14.8/talosctl-cni-bundle-amd64.tar.gz \
    --with-uefi=false
generating PKI and tokens
creating "/home/demo/.talos/cni/bin"
creating "/home/demo/.talos/cni/cache"
creating "/home/demo/.talos/cni/conf.d"
downloading CNI bundle from "https://github.com/siderolabs/talos/releases/download/v1.14.8/talosctl-cni-bundle-amd64.tar.gz" to "/home/demo/.talos/cni/bin"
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
waiting for etcd members to be consistent across nodes: OK
waiting for etcd members to be control plane nodes: OK
waiting for apid to be ready: OK
waiting for all nodes memory sizes: OK
waiting for all nodes disk sizes: OK
waiting for no diagnostics: OK
waiting for kubelet to be healthy: OK
waiting for all nodes to finish boot sequence: OK
waiting for all k8s nodes to report: OK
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

- `--talos-version` and `--kubernetes-version` set the versions that the generated machine configuration is written for. They must match the boot images, because `talosctl` from `main` defaults to the newest versions it knows.
- `--vmlinuz-path` and `--initrd-path` point at the boot images you downloaded.
- `--install-image` is the image that each node installs to its disk on first boot. The installer for v1.14.8 is not published as `ghcr.io/siderolabs/installer:v1.14.8` (our first attempt failed with "not found"), so the tutorial takes it from the Image Factory. The long hexadecimal part is the ID of the image without extensions, which is also the default of the flag.
- `--cni-bundle-url` tells `talosctl` where to download the network plugins for the virtual machines. Without it, a `talosctl` built from source looks for them in a release named after its commit, which does not exist ([issue #32](https://github.com/HeimdallOS/heimdall/issues/32)).
- `--with-uefi=false` boots the virtual machines with BIOS instead of UEFI firmware. Our test machine is itself a virtual machine, and in our first attempt, which booted the nodes from an ISO image with UEFI firmware, the firmware took more than five minutes to print anything and the cluster creation timed out. On a physical machine UEFI should not slow the boot down this much, but we have not recorded that run yet.

While the nodes boot, `talosctl` checks the cluster step by step, from etcd to CoreDNS, and prints each check when it passes. Then it adds the cluster to `~/.kube/config` and prints the addresses of the nodes: the control plane node is `10.5.0.2` and the worker is `10.5.0.3`.

![Creating the cluster and checking it, played at three times the real speed](cluster.gif)

Recording: [cluster.cast](cluster.cast).

## Check the cluster

`talosctl cluster create` ran as root, so the files it wrote in your home directory belong to root. Give them back to your user before you run any other command:

```console
$ sudo chown -R $USER: ~/.talos ~/.kube
```

Ask the control plane node for its version. The client is the `talosctl` you built; the server is the operating system on the node:

```console
$ talosctl --nodes 10.5.0.2 version
Client:
	Tag:         8286834
	SHA:         8286834d
	Built:       
	Go version:  go1.27.5
	OS/Arch:     linux/amd64
Server:
	NODE:        10.5.0.2
	Tag:         v1.14.8
	SHA:         e3d06c54
	Built:       
	Go version:  go1.26.12
	OS/Arch:     linux/amd64
	Enabled:     RBAC
```

List the members of the cluster, which the nodes find through cluster discovery:

```console
$ talosctl --nodes 10.5.0.2 get members
WARNING: 10.5.0.2: server version 1.14.8 is older than client version 8286834.0.0
NODE       NAMESPACE   TYPE     ID                     VERSION   HOSTNAME               MACHINE TYPE   OS                ADDRESSES
10.5.0.2   cluster     Member   first-controlplane-1   1         first-controlplane-1   controlplane   Talos (v1.14.8)   ["10.5.0.2"]
10.5.0.2   cluster     Member   first-worker-1         1         first-worker-1         worker         Talos (v1.14.8)   ["10.5.0.3"]
```

The warning appears because a client built from a commit has no version number to compare, so `talosctl` treats the commit as a very high version. You can ignore it here; it disappears when the client and the nodes come from the same release.

Kubernetes sees both nodes as ready:

```console
$ kubectl get nodes -o wide
NAME                   STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE          KERNEL-VERSION          CONTAINER-RUNTIME
first-controlplane-1   Ready    control-plane   75s   v1.37.1   10.5.0.2      <none>        Talos (v1.14.8)   6.18.67-talos (amd64)   containerd://2.3.8
first-worker-1         Ready    <none>          73s   v1.37.1   10.5.0.3      <none>        Talos (v1.14.8)   6.18.67-talos (amd64)   containerd://2.3.8
$ kubectl get pods -A
NAMESPACE     NAME                                           READY   STATUS    RESTARTS       AGE
kube-system   coredns-65ff559b5f-q5lcj                       1/1     Running   0              77s
kube-system   coredns-65ff559b5f-rfr4k                       1/1     Running   0              77s
kube-system   kube-apiserver-first-controlplane-1            1/1     Running   0              74s
kube-system   kube-controller-manager-first-controlplane-1   1/1     Running   2 (100s ago)   74s
kube-system   kube-flannel-552k8                             1/1     Running   0              75s
kube-system   kube-flannel-rnwj8                             1/1     Running   0              73s
kube-system   kube-proxy-7q2nb                               1/1     Running   0              73s
kube-system   kube-proxy-x6t8c                               1/1     Running   0              75s
kube-system   kube-scheduler-first-controlplane-1            1/1     Running   2 (100s ago)   74s
```

![The terminal after the checks: both nodes are Ready and all system pods are Running](cluster-ready.png)

The control plane runs as static pods on the control plane node, Flannel connects the pods of the two nodes, and CoreDNS answers DNS queries inside the cluster. The controller manager and the scheduler restarted twice while the cluster was starting and then kept running.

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

The [reference](/docs/reference/) lists every `talosctl` command and every machine configuration field. [Why HeimdallOS](/docs/explanation/why-heimdallos/) explains what HeimdallOS changes compared with Talos Linux, and the [test reports](/reports/) show what was tested for each version.

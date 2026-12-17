---
title: Give talosctl the CNI plugins for a local QEMU cluster
description: talosctl cluster create qemu downloads the CNI plugins it needs on the host. Point it at a copy of the plugins with --cni-bundle-url when the default download is not available.
weight: 15
verified: v1.15.0-heimdall.2-53-gf10c0d3a98, 2026-12-16
---
`talosctl cluster create qemu` and `talosctl cluster create dev` connect their virtual machines to the cluster network with CNI plugins that run on your host: `bridge`, `firewall`, `static` and `tc-redirect-tap`. When `~/.talos/cni/bin` does not have them, `talosctl` downloads an archive with the plugins, the CNI bundle, before it starts any virtual machine. The `--cni-bundle-url` flag tells it where to download the bundle from, which you need when the default address does not have one, when you build `talosctl` from source, or when the host has no internet access.

!!! note "Which version this page uses"
    The run on this page used `talosctl` built from `f10c0d3`, the test merge of [pull request #139](https://github.com/HeimdallOS/heimdall/pull/139), which added the flag to `cluster create qemu`. The run happened in the [cni-bundle workflow](https://github.com/HeimdallOS/heimdall/actions/runs/49923499740) on one of our runners. Its nodes booted Talos Linux v1.14.8 from the image factory, because the command checks what `talosctl` does on the host; the operating system of the nodes does not matter here.

## Where talosctl looks by default

`talosctl cluster create qemu --help` shows the default address of the bundle:

```console
$ talosctl cluster create qemu --help | grep -- --cni-bundle-url
      --cni-bundle-url string                    URL or path of the CNI bundle to download when the CNI plugins are missing (${ARCH} is replaced with the host architecture) (default "https://github.com/HeimdallOS/heimdall/releases/latest/download/talosctl-cni-bundle-${ARCH}.tar.gz")
```

A `talosctl` built from a HeimdallOS release tag points at the files of that release: built from `v1.15.0-heimdall.2`, it shows `https://github.com/HeimdallOS/heimdall/releases/download/v1.15.0-heimdall.2/talosctl-cni-bundle-${ARCH}.tar.gz`. A build from a later commit, such as `v1.15.0-heimdall.3-12-gabc1234`, points at the files of the release tag it was built from, here `v1.15.0-heimdall.3`. A build with no HeimdallOS release tag, like the one above, points at the release that GitHub marks as the latest. The release files are named `talosctl-cni-bundle-amd64.tar.gz` and `talosctl-cni-bundle-arm64.tar.gz`, and `talosctl` replaces `${ARCH}` with the architecture of your host. HeimdallOS publishes these files starting with the release that follows v1.15.0-heimdall.2, so with a `talosctl` built from v1.15.0-heimdall.2 or earlier, or from a build with no release tag while no release is marked as the latest, pass the address of a bundle yourself.

## Download the plugins from another address

Pass the address with `--cni-bundle-url`. Quote it, so that your shell leaves `${ARCH}` for `talosctl` to replace. Any bundle with the four plugins works, for example a file from a HeimdallOS release, a bundle from the Talos Linux releases such as `https://github.com/siderolabs/talos/releases/download/v1.15.0-rc.0/talosctl-cni-bundle-${ARCH}.tar.gz`, or a copy on a web server in your own network.

In our run the bundle came from a web server on the host, and `talosctl` ran as root with its own home directory, which had no plugins yet:

```console
$ ls /var/lib/heimdall-cni-check/.talos/cni/bin
ls: cannot access '/var/lib/heimdall-cni-check/.talos/cni/bin': No such file or directory
$ talosctl cluster create qemu --name cni-check --talos-version v1.14.8 --kubernetes-version 1.37.1 --controlplanes 1 --workers 1 --cni-bundle-url 'http://127.0.0.1:18232/talosctl-cni-bundle-${ARCH}.tar.gz'
downloading asset from "https://factory.talos.dev/image/376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba/v1.14.8/metal-amd64.iso" to "/var/lib/heimdall-cni-check/.talos/cache/https---factory.talos.dev-image-376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba-v1.14.8-metal-amd64.iso"
generating PKI and tokens
created controlplane.yaml
created worker.yaml
creating "/var/lib/heimdall-cni-check/.talos/cni/bin"
creating "/var/lib/heimdall-cni-check/.talos/cni/cache"
creating "/var/lib/heimdall-cni-check/.talos/cni/conf.d"
downloading CNI bundle from "http://127.0.0.1:18232/talosctl-cni-bundle-amd64.tar.gz" to "/var/lib/heimdall-cni-check/.talos/cni/bin"
creating state directory in "/var/lib/heimdall-cni-check/.talos/clusters/cni-check"
creating network cni-check
...
waiting for all k8s nodes to report schedulable: OK

merging kubeconfig into "/var/lib/heimdall-cni-check/.kube/config"
...
NODES:

NAME                       TYPE           IP         CPU    RAM      DISK
cni-check-controlplane-1   controlplane   10.5.0.2   2.00   2.1 GB   11 GB
cni-check-worker-1         worker         10.5.0.3   2.00   2.1 GB   11 GB
$ ls /var/lib/heimdall-cni-check/.talos/cni/bin
bridge	firewall  static  tc-redirect-tap
```

`talosctl` replaced `${ARCH}` with `amd64`, downloaded the bundle into `~/.talos/cni/bin` and only then created the network and the virtual machines. The Kubernetes version is set explicitly because the default of this `talosctl`, 1.38.0-rc.1, is newer than Talos Linux v1.14.8 accepts.

Recording: [cni-bundle.cast](cni-bundle.cast).

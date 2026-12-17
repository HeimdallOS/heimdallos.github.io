---
title: "HeimdallOS: why we forked Talos Linux and what's in the new release"
description: "Why we forked Talos Linux, how HeimdallOS works, what's in the v1.15.0-heimdall.2 release and how to move to it from Talos."
date: 2026-12-15
author: Timur Tukaev
image: cover.png
---

Talos Linux is one of the best operating systems for Kubernetes (not everyone will agree :). It has no shell and no SSH, you configure a node entirely through an API protected by mutual TLS (mTLS), and upgrades are atomic and roll back if something goes wrong. Plenty of people run Talos in production and are glad an operating system like it exists.

In December 2026, George Gaál ([@gecube](https://t.me/gecube) on Telegram) messaged me and suggested forking Talos. We did it that same day and called the fork HeimdallOS. In this post I'll explain why we did it, how the project works, what's in the v1.15.0-heimdall.2 release we just shipped, and how to move to it from Talos or apply our patch set to upstream Talos without replacing the whole system. I'll also cover our plans and how you can get involved. One important note: this project has nothing to do with Cozystack or Ænix. I take part in it personally. Cozystack, for its part, currently plans to move to Kairos as its main installation method.

## Why we decided to fork at all

In September 2026, Yardi, a privately held enterprise software company, bought Sidero Labs, the company that develops Talos. Sidero Labs promised that Talos would keep its MPL-2.0 license, and today we have no reason to doubt that promise. What worries us is something else: a system that runs thousands of clusters depends on the plans of a single company, and outside contributors have no formal way to influence those plans. On top of that, Yardi is clearly more interested in virtualization, and several key people left Sidero after the acquisition (some of them with unflattering words about how things turned out).

That dependence on one company is already visible. The discovery service that Talos nodes use by default to find each other is under the Business Source License, and until December 2030 you can't run it yourself in production for free. Omni, the management center for Talos clusters, ships under the same license. Every Talos image carries an SBOM, but FIPS builds, curated VEX and signed attestations, which security teams need to close vulnerability reports, come only with the paid Enterprise edition. Raspberry Pi 5 isn't officially supported: the community maintains it on its own kernel fork, Sidero sells board support under contract, and the issue about Pi 5 failing to boot has collected 43 reactions. Meanwhile, the company is investing in new commercial products: Talos Director, a paid virtualization platform with live migration and VMware conversion built on the hypervisor that ships in Talos 1.15, and Talos for AI workloads. Not surprisingly, attempts to bring features into the system that compete with those paid products get blocked right away.

Talos is also a system whose developers hold very firm opinions on how everything should work. When a user needs something different, all they can do is ask, and the answer depends on the plans of one vendor. We collected the most common complaints from issues, Hacker News threads and production write-ups. Some of the pain is built into the architecture, but many things are perfectly fixable and simply go unanswered for years: of the 60 most popular closed issues, a bot closed twenty as "not planned". They include ping and traceroute from a node and JSON Patch support for multi-document configuration. `talosctl reset` wipes a node without asking for confirmation, and people mix it up with `reboot`. A reboot can hang on a volume that fails to unmount: Talos 1.14.8 gets out of it in 5 to 7 minutes, but when an NFS server stops answering, a node on Talos 1.15.0-rc.0 stays in the reboot until the server comes back, and it did so in all three of our runs ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49807015423)). HeimdallOS v1.15.0-heimdall.3, due on December 21, puts a deadline on the whole reboot, and in the same test the node is back in under 11 minutes ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49843651713)).

In our view, an operating system that many companies depend on shouldn't depend on the plans of one owner, and open source controlled by a single private company isn't really open source. So we created a GitHub organization for the fork that no company owns, and we want to develop it together with everyone who shares that view. Of course, it may not work out. But, as the saying goes, dum spiro spero.

## Why the name

In Greek myth, Talos was a bronze giant who guarded Crete and walked around the island three times a day. Heimdall is a guardian too, in Norse mythology: he stands at the Bifröst bridge, sees for hundreds of miles and can hear grass grow. And Idris Elba is a charming guy, let's be honest :) Besides, Talos is a trademark of Sidero Labs, so the project's new materials, images and programs don't use that name.

## How HeimdallOS works

For now, we aren't rewriting Talos from scratch. Every HeimdallOS release is a Talos release plus a small series of our patches on top. The kernel, packages and kubelet stay upstream. Whatever we add runs outside the base system wherever possible: as separate services, node extensions, standalone programs and cluster add-ons. We patch Talos code only to fix a bug or when external patches and modules can't solve the problem. That way, every new Talos release reaches us quickly, and we don't drown in conflicts when we carry our patches forward.

Our model is the relationship between Linux Mint and Ubuntu. A Talos user installs HeimdallOS on their cluster node by node without rewriting anything, because the API, the machine config format and the upgrade path stay compatible. Right after that, they get the fixes, additional open services and the results of our checks. Over time, a clean install will become a standalone distribution with its own names, images and tools.

HeimdallOS offers three things. First, open replacements for Sidero's closed services: the discovery service and the image builder already exist, and network installation and automatic node enrollment come next. Second, fixes that haven't made it into Talos for years. Third, extensive checks of every release, with public reports.

## What's in v1.15.0-heimdall.2

This release is built from the Talos 1.15 branch. Sidero hasn't published a stable 1.15 yet, so our releases ship as prereleases for now. As soon as Sidero releases v1.15.0, our bot will rebase the patch series onto that tag and run every check.

The installer and system images are in `ghcr.io/heimdallos`, and the boot images, `talosctl` for Linux and macOS, SBOMs, checksums and signatures are on the release page: https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.2. The same page has the full list of changes since the first release. Below are the most visible ones.

### Managing nodes with kubectl

Every node serves `node.heimdallos.dev`, a Kubernetes-style API (registered through the API Aggregation Layer). Node state becomes Kubernetes resources: you can look at interfaces, addresses, routes, disks and services with the familiar `kubectl get` and select them by label. Reboots and resets become resources too, RBAC grants permission to run them, and each such operation lands in the Kubernetes audit log. You don't need a separate tool with its own configuration and certificates for any of this (although we kept talosctl in this release, and in later releases we'll keep talosctl as an alias for kubectl for the convenience of Talos Linux users).

```console
$ kubectl get nodeinfos
NAME                      NODE                      TYPE           VERSION          STAGE     READY
e2e-qemu-controlplane-1   e2e-qemu-controlplane-1   controlplane   v1.15.0-e2e.81   running   true
e2e-qemu-worker-1         e2e-qemu-worker-1         worker         v1.15.0-e2e.81   running   true
$ kubectl get nodeservices -l node.heimdallos.dev/name=e2e-qemu-worker-1
NAME                           NODE                SERVICE      STATE     HEALTH
e2e-qemu-worker-1.apid         e2e-qemu-worker-1   apid         Running   healthy
e2e-qemu-worker-1.containerd   e2e-qemu-worker-1   containerd   Running   healthy
e2e-qemu-worker-1.kubelet      e2e-qemu-worker-1   kubelet      Running   healthy
e2e-qemu-worker-1.machined     e2e-qemu-worker-1   machined     Running   healthy
...
```

![Node resources in kubectl](kubectl-nodes.gif)

Node upgrades and applying machine config through kubectl will arrive in the next release. In that release, `talosctl` also becomes an alias that translates the old commands into requests to the new API and shows the `kubectl` command that does the same thing. The details are in the documentation: https://heimdallos.github.io/docs/how-to/manage-nodes-with-kubectl/.

### A node reset that doesn't break the cluster

In Talos, `talosctl reset` wipes a node the moment you press Enter. It doesn't show what it will erase and doesn't ask for confirmation, so a typo like `reset` instead of `reboot` costs you a whole node. It also doesn't warn you that resetting two of three control plane nodes leaves etcd without quorum, after which the cluster stops accepting any changes.

Our `talosctl reset` first shows exactly what it will erase, then asks you to type the node name, and refuses a reset that would cost etcd its quorum. It counts a node that doesn't respond as a lost etcd member rather than a live one, so it can't miscount the quorum. We wrote the logic of this check in TLA+, a language for formally specifying algorithms, and a model checker went through every possible cluster state in the model without finding one where the check would let through a reset that leaves etcd without quorum.

```console
$ talosctl -n 10.5.0.2,10.5.0.3 reset --graceful=false
You are about to RESET (wipe) 2 nodes:
  ...
Warning: after this, etcd will have 1 of 3 members and loses quorum.
This cannot be undone.
refusing to reset: etcd would keep 1 of 3 members, but it needs 2 to keep quorum, so the cluster would stop accepting changes; nothing was changed. Pass --force-quorum-loss to go ahead anyway
```

![A node reset with confirmation, refused because of quorum loss](reset.gif)

How to reset nodes and wipe disks is described at https://heimdallos.github.io/docs/how-to/reset-and-wipe/.

### Other fixes

We fixed several more places where Talos tells the user something that isn't true or puts them at risk. In Talos, `talosctl upgrade` reports a successful upgrade on the node's very first response after the reboot, even though its API keeps restarting for a few more seconds, and the next command fails with `connection refused`. `talosctl rollback` in Talos rolls the node back without draining its pods and without printing anything. In HeimdallOS, `upgrade` returns only when the node has booted again and is ready to work, and `rollback` drains the node's pods before the rollback and shows how it's going.

`talosctl patch` in Talos prints its success line before it looks at the node's response, so a rejected configuration first looks applied. In HeimdallOS, the success line appears only after the node has accepted the change.

`talosctl wipe disk` with the `--dry-run` flag, which is supposed to show what would happen and nothing more, accepts any disk name in Talos and reports that everything is fine. The real command with a typo in the name then fails only after the operator has confirmed the wipe. In HeimdallOS, the command checks that the node has such a disk before asking for confirmation, with `--dry-run` as well.

`talosctl rotate-ca` in Talos prints the private keys of the cluster's certificate authorities to the terminal, and anyone who sees that output in CI logs or a screen recording can issue themselves an administrator certificate. In HeimdallOS, the command shows only the SHA-256 fingerprints of the certificates, which you can compare with the files on disk.

Talos encrypts the support bundle, an archive of node logs and state for troubleshooting, with the keys of Sidero employees by default, so even the person who collected it can't open it. In HeimdallOS, the bundle is saved unencrypted, and if you need to send it to someone, you choose whose keys to encrypt it for.

The last fix concerns labels. If a worker's configuration changes labels and taints at the same time, Talos applies neither, even though `talosctl patch` reports success: a worker isn't allowed to change its own taints, and the labels get rejected along with them. In HeimdallOS, the labels are applied, and the command warns you right away that the worker can't change its taints.

### Network diagnostics from the node itself

In Talos, ping and traceroute from a node run through `talosctl debug`, which starts a privileged container on the node, so the node first has to pull an image with the tools or receive it as an archive. When the node can't reach a registry, which is often the very problem you're debugging, that's one more obstacle. In HeimdallOS, ping, traceroute, DNS and HTTP checks are built into the node API and need no image at all, so they work even when the node can't reach a registry or kubelet is broken. Each check has its own permission, and how to use them is described at https://heimdallos.github.io/docs/how-to/network-diagnostics/.

![ping from a node through the API](ping.gif)

### Discovery inside the cluster

Talos uses a discovery service so that the nodes of a cluster can find each other, build the encrypted KubeSpan mesh between them and show the member list. By default that's `discovery.talos.dev`, a service Sidero runs on the internet. It's free to use, but the cluster then depends on an outside service: discovery doesn't work in a network without internet access, and the service sees the cluster ID and the addresses the nodes connect from. You can run the service yourself too, but its code is under the Business Source License, so running it in production takes a commercial license from Sidero.

We wrote our own discovery service from scratch under Apache-2.0. It speaks the same protocol as Sidero's, so nodes and clients can't tell the difference. In HeimdallOS, it's built into the system: every control plane node runs the `discoveryd` service, and `talosctl gen config` writes its address into the configuration, so a new cluster uses it without a single extra setting. The node issues the service's certificate itself from the cluster CA that the other nodes already trust, so there's no separate certificate authority to set up and no certificates to copy around by hand. The service accepts records only for its own cluster and saves them to disk, so after a restart it knows every member right away.

There's no single server whose failure would stop discovery, either. Every node registers with all control plane nodes at once, so the cluster keeps its member list while one of them is down. On the test bed, we restarted the service on one control plane node and rebooted another, and the remaining nodes saw all four members the whole time. A capture of the network traffic over the entire run contains not a single request to `discovery.talos.dev`.

You can also run the same service on its own: for several clusters at once, or in a cluster on plain Talos, where it runs as a static pod (more on that below). The details are at https://heimdallos.github.io/docs/how-to/in-cluster-discovery/.

![The cluster member list through discovery on the control plane](discovery.gif)

### Building images from a recipe

You can build Talos images yourself too: locally with the imager container or in your own copy of Image Factory. But since 1.14, Sidero publishes the ready-made installer only through its own factory, and running a factory for a handful of images is a heavy option. We made it simpler. You describe an image with the extensions, kernel arguments and board overlay you need in a short YAML recipe:

```yaml
extensions:
  - iscsi-tools
kernelArgs:
  - console=ttyS0
overlay:
  name: rpi_generic
```

One `docker run` of our imager builds such an image, and for ongoing use there's the image-builder service: it builds images on request, stores and signs them, and serves the installer for `talosctl upgrade`. Every file comes with a SHA-256 checksum and a Sigstore signature for free. Next, image-builder will learn to accept schematics in the Image Factory format and serve the same IDs and URL paths, so Image Factory and Omni users will only have to change the address when they switch. How to build images is described at https://heimdallos.github.io/docs/how-to/custom-images/.

![Building an ISO from a recipe](image-recipe.gif)

## How to move from Talos to HeimdallOS

HeimdallOS keeps the API and the machine config format, so moving is an operating system upgrade, not a reinstall. You upgrade nodes one at a time with an ordinary `talosctl upgrade` and the HeimdallOS installer, and each node keeps its configuration, its etcd data and its pod volumes. You can move from the Talos release HeimdallOS is built on or from the one before it: HeimdallOS v1.15 accepts nodes running Talos v1.14.

Before you start, check the cluster's health and take an etcd snapshot so that you can restore the cluster if something goes wrong:

```console
$ talosctl -n 10.5.0.2 health --control-plane-nodes 10.5.0.2,10.5.0.3,10.5.0.4 --worker-nodes 10.5.0.5
$ talosctl -n 10.5.0.2 etcd snapshot etcd.snapshot
```

Then upgrade the control plane one node at a time, and move on to the next node only when the previous one is back in service. The workers come after them:

```console
$ talosctl -n 10.5.0.2 upgrade --image ghcr.io/heimdallos/installer:v1.15.0-heimdall.2
```

![Moving a control plane node from Talos to HeimdallOS](move-from-talos.gif)

On our test bed, we moved a Talos v1.14.8 cluster of three control plane nodes and one worker this way. During the move, it ran a stateful application and a web service that a client called once a second. The client sent 1,390 requests, and the service answered every one of them. etcd kept all three members the whole time. Every second, the stateful application added one to a number in a file on its volume, and after the worker rebooted it continued counting from the last number it had written, which means the data on the volume survived the move. Then we switched discovery from Sidero's service to the service inside the cluster.

To go back to Talos, run the same `talosctl upgrade` command, only with the Talos installer of the version the node ran before the move. On the test bed, we moved one control plane node back to Talos v1.14.8 this way, and the cluster kept working with a mix of nodes.

![Moving a node back to Talos](back-to-talos.gif)

A step-by-step guide with the full output of every command, client compatibility tables and checks of Terraform, talhelper, talm and Cluster API is at https://heimdallos.github.io/docs/how-to/move-from-talos/.

## How to get the benefits of HeimdallOS while staying on Talos

You don't have to switch to a new OS entirely. If you want to stay on Talos but need our fixes or services, you can take them separately.

The first way is to build your own Talos with our patches. With every release we publish a `heimdall-patches-<version>.tar.gz` archive: it holds every change we've made to the Talos code since the commit HeimdallOS split off from, one file per change. If you apply them in order to the Talos source at that commit, you get the source of the HeimdallOS release. The script that publishes the archive checks this itself: it applies all the patches to clean Talos, compares the result with the release source, and publishes the archive only if every file matches.

If you don't need all of HeimdallOS but, say, a single fix, apply just that file to your Talos. Here's how to take the `talosctl rotate-ca` fix that stops the command from printing private keys:

```console
$ git clone https://github.com/siderolabs/talos && cd talos
$ git checkout 60990b12d8c5914b9ae0cdfd45632d81d3342342
$ tar xzf heimdall-patches-v1.15.0-heimdall.2.tar.gz
$ git apply --3way heimdall-patches-v1.15.0-heimdall.2/0041-fix-rotate-ca-print-CA-fingerprints-instead-of-private-keys.patch
```

What each patch does, which files it changes and why we keep it in the Talos code instead of moving it into a separate service or extension is described at https://heimdallos.github.io/docs/project/patch-series/.

The second way is to run our discovery service in a Talos cluster. There's a recipe for Talos v1.14 and later: a script generates certificates and two machine config patches, after which the service runs as a static pod on every control plane node and all nodes register with it instead of `discovery.talos.dev`. The recipe is in the https://github.com/HeimdallOS/discovery-service repository, in `docs/talos-in-cluster.md`.

The third way is to use our `talosctl` with Talos nodes. It works with the Talos 1.15 API, and on a Talos v1.15.0-rc.0 cluster it passed all thirteen of our command checks, including a reset dry run and a Kubernetes upgrade. The protection against accidental resets and the etcd quorum check run on the client side, so they work on Talos nodes too.

## How we check every release

Talos runs its CI on Sidero's machines, so we built our own runners with hardware virtualization and check every release on live clusters in QEMU. The results of every run, including failed ones, are published at https://heimdallos.github.io/reports/.

On the first release, a full Kubernetes conformance run passed all 467 tests without a single failure. All four Pod Security Standards checks passed. The CIS Benchmark gave 74 passes, 22 failures and 60 warnings; we don't hide the failures but go through them one by one and explain why each one fires. Failure scenarios take etcd members down, cost the cluster its quorum, cut the network and fill disks, and then check that no acknowledged write was lost. One of these runs found a bug: setting `up: false` on an interface didn't bring it down if DHCP was running on it.

![A network partition between etcd members and a check that no data was lost](etcd-partition.gif)

Every night, the test bed runs 78 attacks on the latest release: it tries to escape from a pod to the node, read secrets from the machine config and gain extra privileges through the node API. So far, no attack has succeeded (well, we haven't been super persistent yet). How all these checks work is described at https://heimdallos.github.io/docs/project/testing/.

## What's in the documentation

The documentation is at https://heimdallos.github.io/docs/. It isn't complete yet and mostly covers how HeimdallOS differs from Talos: moving from Talos, kubectl, resets and disk wipes, network diagnostics, in-cluster discovery, building images, upgrades and rollbacks, and the checks and reports. We wrote every page from a live run on the test bed, with a terminal recording and real command output. The differences from Talos are collected in one table at https://heimdallos.github.io/docs/project/differences/.

For everything that works the same in both systems, the Talos documentation still applies for now: https://docs.siderolabs.com/talos. We'll finish our own complete documentation soon; it just has to be written from scratch.

## What's next

Three interesting features are coming in the next releases. The first is `talosctl` as a thin wrapper over the node API, and with it node upgrades and applying machine config through kubectl. The second is our own kernel, signed with our key: only with it can we ship our own kernel modules and extensions, and it also lets us support Raspberry Pi 5 officially. The third is an Image Factory compatibility layer for image-builder.

After that, HeimdallOS gets two naming modes. A node that came from Talos keeps using the old names of resources, labels and files, while a clean install gets HeimdallOS names. A migration tool will find everything in the cluster that refers to the old names, show a plan and switch the cluster from one mode to the other so that applications keep working. Then we'll take on installation without human involvement: new servers will boot over the network, prove through the TPM that they booted our signed image, and join the cluster on their own. We'll also offer SSH as an optional extension for those whose security policy requires emergency access to a node, and nodes without the extension stay exactly as they are today.

The longest task is moving all the code to Apache-2.0 (we may decide not to, but we may well go for it). New files already ship under Apache-2.0, and inherited code stays under MPL-2.0 until its authors agree to relicense it or we rewrite it as a clean-room implementation. In a clean room, one group reads the old code and writes a specification and tests, and another group, which has never seen that code, writes a new implementation that passes the same tests. The full plan is in ROADMAP.md: https://github.com/HeimdallOS/heimdall/blob/main/ROADMAP.md.

## Who owns the project

Nobody owns the project, and that's the whole point. HeimdallOS doesn't ask contributors to sign a contributor license agreement and doesn't take their copyright: every author keeps the rights to their own code. So moving HeimdallOS to a closed license or the Business Source License would take the consent of every author, and nobody will ever collect it. The code ships only under Apache-2.0 and MPL-2.0, and the only license change the project allows is a move from MPL-2.0 to Apache-2.0. Every feature is open: there are no paid features or closed components and there never will be, and the services the system uses by default are open, so anyone can run them. Companies can sell support, hosting and services around HeimdallOS, but they can't close any part of the project itself.

All maintainers own the GitHub organization, and its owners always include people from at least two different companies. Maintainers who work for the same employer get no more than a third of the votes between them, however many of them there are. Decisions are made by lazy consensus: a proposal is posted in an issue, a PR or a discussion, and it's accepted if no maintainer objects within a week. If an objection can't be resolved in discussion, the maintainers vote, and every vote is recorded publicly. The full rules are in GOVERNANCE.md: https://github.com/HeimdallOS/heimdall/blob/main/GOVERNANCE.md.

## How to join

Anyone can use HeimdallOS, report problems and send PRs. The code is at https://github.com/HeimdallOS, and the documentation and reports are at https://heimdallos.github.io. Report bugs in issues, bring questions and proposals to GitHub Discussions, and chat with the community in our Slack workspace at https://heimdallos.github.io/slack/ or the Telegram group at https://t.me/heimdallOS.

Every Tuesday at 20:00 Almaty time (15:00 UTC), we hold an open meeting on Google Meet where we discuss where the project is going, go through issues and PRs, and hand out tasks. Anyone can come and speak up, and you don't need to write code first. The meeting calendar in your time zone is at https://heimdallos.github.io/meeting/.

We welcome companies as well as individuals. If you run Talos in production or build a product on it, invite your engineers to our meetings and nominate them as maintainers. How to become a maintainer is described in MAINTAINERS.md: https://github.com/HeimdallOS/heimdall/blob/main/MAINTAINERS.md.

---
title: "HeimdallOS v1.15.0-heimdall.3: reboots that finish, VEX in every release"
description: "The third HeimdallOS release limits how long a reboot can take, checks every release for known vulnerabilities, fixes DoH connections and local QEMU clusters."
date: 2026-12-17
author: Timur Tukaev
---

We have released HeimdallOS v1.15.0-heimdall.3. Like the earlier releases, it is a prerelease, because it is built from the Talos 1.15 branch, which has no final release yet. The images are in `ghcr.io/heimdallos`, and the boot images, `talosctl`, SBOMs, checksums and signatures are on the release page: https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.3. Below are the changes that matter most to users.

## A reboot always finishes

Before a node reboots, shuts down or upgrades, it stops its pods and services and unmounts its volumes. When a pod writes to an NFS volume and the NFS server stops answering, a node on heimdall.2 never finished the reboot: in our test it was still stuck 20 minutes later, when the test gave up ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49821649761)). The new `ShutdownConfig` document limits the whole stop to a timeout, 10 minutes by default. When the timeout passes, the node logs the step it is stuck in, flushes its disks and reboots. In the same test, the node came back 10 minutes and 47 seconds after the reboot request ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49843651713)). An upgrade is limited the same way up to the moment the node writes the new version to disk, so a stuck upgrade reboots the node into the version it already runs. How to set the timeout and read the log is described in [Limit how long a reboot can take](/docs/how-to/bound-shutdown-time/).

## Every release is checked for known vulnerabilities

Before a release is published, the release workflow builds an SBOM for every image and scans it with Trivy and Grype. If either scanner finds a fixable high or critical vulnerability that we haven't assessed, the release is not published. Our assessments go out with the release as an OpenVEX file and as a signed attestation on every image, so a security team can see which reported vulnerabilities don't affect HeimdallOS and why. [How we prove what is in an image](/docs/explanation/image-evidence/) explains how to verify this.

## DoH connections close when the servers change

When a node resolves names over DNS-over-HTTPS and the configuration switches to other servers, heimdall.2 kept the connection to the old server open for 90 seconds, until the idle timeout closed it. Now the node closes it within two seconds of the switch, and no queries fail in the meantime. We checked this on a live cluster, switching between 1.1.1.1 and 8.8.8.8 three times under a load of 16 parallel query loops ([run](https://github.com/HeimdallOS/heimdall/actions/runs/49944693405)). Jens van de Wiel contributed the fix.

## Local QEMU clusters work without extra steps

`talosctl cluster create qemu` downloads the CNI plugins when the host lacks them. Our `talosctl` looked for them at an address that didn't exist, so a local cluster wouldn't start. Now the release publishes the plugins for amd64 and arm64, and `talosctl` downloads them from the release it was built from. A new `--cni-bundle-url` flag lets you point it elsewhere ([run](https://github.com/HeimdallOS/heimdall/actions/runs/50087950056)). New local clusters are called `heimdallos-default` instead of `talos-default`; when you don't pass `--name`, commands such as `show` and `destroy` still find a `talos-default` cluster you created earlier and say so in a warning. Siegfried Stumpfer contributed this change.

## How to upgrade

A node moves to this release with an ordinary `talosctl upgrade` and the installer from the release:

```console
$ talosctl -n <node> upgrade --image ghcr.io/heimdallos/installer:v1.15.0-heimdall.3
```

If you are coming from Talos, follow the steps in [our previous post](/blog/heimdall-2-release/#how-to-move-from-talos-to-heimdallos): check the cluster's health, take an etcd snapshot and upgrade the control plane one node at a time.

The full list of changes is on the release page. Questions and feedback are welcome in our Slack workspace at https://heimdallos.github.io/slack/, in GitHub Discussions and at the community meeting every Tuesday at 15:00 UTC: https://heimdallos.github.io/meeting/.

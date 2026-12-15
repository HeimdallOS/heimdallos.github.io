---
title: Keep cluster discovery inside the cluster
description: HeimdallOS control plane nodes run the discovery service themselves, so a cluster finds its nodes and builds its KubeSpan mesh without contacting discovery.talos.dev. Check it on a new cluster, use it with configuration from the Talos talosctl, and move an existing cluster to it.
weight: 20
verified: v1.15.0-e2e.96, 2026-12-11
---
A HeimdallOS cluster finds its own nodes through a discovery service that runs on its control plane nodes, and a new cluster does this by default. No node sends its cluster ID or its addresses to a service outside the cluster, and a cluster in a network without internet access still builds its member list and its KubeSpan mesh.

Talos Linux sends this data to `discovery.talos.dev`, a service run by Sidero Labs. The server code behind it is under the Business Source License, so you cannot run it yourself on the same terms as the rest of the system. The node records are encrypted with a key derived from the cluster secret, but the service still learns the cluster ID and the public addresses of the nodes, and the cluster depends on a third party on the internet. HeimdallOS replaces it with `discoveryd`, a system service on every control plane node built from [HeimdallOS/discovery-service](https://github.com/HeimdallOS/discovery-service), an implementation of the same protocol under the Apache License 2.0.

!!! note "Which version this page uses"
    The run on this page used HeimdallOS v1.15.0-e2e.96, a test build of the [pull request](https://github.com/HeimdallOS/heimdall/pull/55) that added `discoveryd` (commit [0afc096](https://github.com/HeimdallOS/heimdall/commit/0afc096867722e717aecf2b32bfb86cf26492d79)). The page will be recorded again on the first release that contains it. The [candidate report](/reports/2026-12-13-discovery-candidate/) separates later successful generic QEMU and unit checks from the current build gate, which is blocked by [registry authentication failures](/reports/2026-12-13-discovery-registry-auth/) before test execution. This feature has not shipped in heimdall.2.

## How it works

Every control plane node runs `discoveryd` on TCP port 3000. The service presents a certificate that machined issues from the machine CA, which every node of the cluster already trusts, so the nodes need no extra certificate or CA in their configuration. It accepts records only for the cluster it belongs to and keeps a snapshot of its state in `/var/lib/discoveryd`, so a restarted instance starts with the records it had. Workers do not run it.

`talosctl gen config` and `talosctl cluster create` from HeimdallOS write the discovery endpoint as the host of the cluster endpoint on port 3000, for example `https://10.5.0.2:3000/` for the cluster endpoint `https://10.5.0.2:6443`. A control plane node runs `discoveryd` when one of its discovery endpoints is that address. Each node registers with this endpoint and, once it learns the other control plane nodes, with the instance on each of them, so the cluster keeps its member list while one control plane node is down.

## The test cluster

We ran the end-to-end test of the pull request on a runner of the project, an Ubuntu virtual machine with nested virtualization. The test created a cluster of three control plane nodes and one worker in QEMU, with KubeSpan enabled and no discovery option at all, so the configuration came from the defaults of `talosctl cluster create`:

```console
$ talosctl cluster create --provisioner=qemu --name=e2e-discovery --controlplanes=3 --workers=1 \
    --disk=6144 --disk-preallocate=false --memory=3072 --memory-workers=2048 --cpus=2 --cpus-workers=2 \
    --cidr=172.20.1.0/24 --with-kubespan --with-uefi=false \
    --install-image=172.20.1.1:5005/heimdallos/installer:v1.15.0-e2e.96 ...
```

Before the cluster booted, the runner rejected all traffic from the cluster network to the addresses of `discovery.talos.dev` and started recording every DNS query that the nodes sent.

## Check that the nodes use the service in the cluster

`discoveryd` ran on every control plane node and reported a successful health check:

```console
$ talosctl -n 172.20.1.2 service discoveryd
NODE     172.20.1.2
ID       discoveryd
STATE    Running
HEALTH   OK
EVENTS   [Running]: Health check successful (4m12s ago)
         [Running]: Started task discoveryd (PID 744) for container discoveryd (4m17s ago)
         [Preparing]: Creating service runner (4m25s ago)
         [Preparing]: Running pre state (4m25s ago)
         [Waiting]: Waiting for volumes /var/lib, /var/lib/discoveryd to be mounted (4m29s ago)
         [Waiting]: Waiting for volumes /var/lib, /var/lib/discoveryd to be mounted, service "containerd" to be "up", time sync, network (4m30s ago)
         [Starting]: Starting service (4m30s ago)
```

On the worker, `talosctl service discoveryd` returned an error, because the service is not defined on workers. The worker listed all four members of the cluster:

```console
$ talosctl -n 172.20.1.5 get members
NODE         NAMESPACE   TYPE     ID                             VERSION   HOSTNAME                       MACHINE TYPE   OS                            ADDRESSES
172.20.1.5   cluster     Member   e2e-discovery-controlplane-1   2         e2e-discovery-controlplane-1   controlplane   HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.2","fd7c:c4ef:d898:5702:b8c6:eeff:fee6:bf45"]
172.20.1.5   cluster     Member   e2e-discovery-controlplane-2   1         e2e-discovery-controlplane-2   controlplane   HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.3","fd7c:c4ef:d898:5702:685a:a7ff:fef3:838f"]
172.20.1.5   cluster     Member   e2e-discovery-controlplane-3   1         e2e-discovery-controlplane-3   controlplane   HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.4","fd7c:c4ef:d898:5702:828:f2ff:fe87:7b9c"]
172.20.1.5   cluster     Member   e2e-discovery-worker-1         2         e2e-discovery-worker-1         worker         HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.5","fd7c:c4ef:d898:5702:e4c2:c0ff:fe14:c46"]
```

A node also learns members from the Kubernetes API, so the member list alone does not prove that discovery works. Records that a node received from a discovery service have IDs that start with `service/` in the `cluster-raw` namespace, and the worker had one for each control plane node. Its KubeSpan connections to all three were up:

```console
$ talosctl -n 172.20.1.5 get affiliates --namespace cluster-raw
NODE         NAMESPACE     TYPE        ID                                                     VERSION   HOSTNAME                       MACHINE TYPE   ADDRESSES
172.20.1.5   cluster-raw   Affiliate   service/MbGbYu2GfWo8c49oNXkijiNyDLC1zjdpxre5RqgDfYFA   2         e2e-discovery-controlplane-2   controlplane   ["172.20.1.3","fd7c:c4ef:d898:5702:685a:a7ff:fef3:838f"]
172.20.1.5   cluster-raw   Affiliate   service/dlfCTfBDVyxdSeCd7qcjpGNvJmKlLJt8sgfCCOnQkETD   1         e2e-discovery-controlplane-3   controlplane   ["172.20.1.4","fd7c:c4ef:d898:5702:828:f2ff:fe87:7b9c"]
172.20.1.5   cluster-raw   Affiliate   service/hiIaT2Osd00kMQ8xSXBoSTGZnNM9ZKugjEezp4HUKcT    185       e2e-discovery-controlplane-1   controlplane   ["172.20.1.2","fd7c:c4ef:d898:5702:b8c6:eeff:fee6:bf45"]
$ talosctl -n 172.20.1.5 get kubespanpeerstatuses
NODE         NAMESPACE   TYPE                 ID                                             VERSION   LABEL                          ENDPOINT           STATE   RX       TX
172.20.1.5   kubespan    KubeSpanPeerStatus   7rpveg13vFhP1iR4uODJLE7J7f427ZKywD6bVz6WVl4=   17        e2e-discovery-controlplane-3   172.20.1.4:51820   up      669252   281180
172.20.1.5   kubespan    KubeSpanPeerStatus   PTdy4MphcGNx2KUY6d7MUBy8ibRdifNSbHqD8KrCBXc=   16        e2e-discovery-controlplane-1   172.20.1.2:51820   up      699644   511632
172.20.1.5   kubespan    KubeSpanPeerStatus   QM8uI1q380/HWvmyGlMkzw3+0ACvdqAS/wdXLf6XLig=   16        e2e-discovery-controlplane-2   172.20.1.3:51820   up      245092   103308
```

The test ran the same checks on every node; each one listed four members and had three KubeSpan connections up.

## Restart the service and reboot a control plane node

`discoveryd` writes its state to disk when it stops and reads it back when it starts. The test restarted the service on the second control plane node with `talosctl -n 172.20.1.3 service discoveryd restart`, and its log shows that the new instance started with the records of all four nodes:

```console
$ talosctl -n 172.20.1.3 logs discoveryd
172.20.1.3: time=2026-12-11T22:40:48.212Z level=INFO msg="restored snapshot" path=/var/lib/discoveryd/state.json affiliates=0
172.20.1.3: time=2026-12-11T22:40:48.436Z level=INFO msg="discovery service started" grpc=[::]:3000 http="" tls=true single_cluster=true
172.20.1.3: time=2026-12-11T22:45:19.683Z level=INFO msg="shutting down"
172.20.1.3: time=2026-12-11T22:45:19.756Z level=INFO msg="wrote final snapshot" path=/var/lib/discoveryd/state.json
172.20.1.3: time=2026-12-11T22:45:23.469Z level=INFO msg="restored snapshot" path=/var/lib/discoveryd/state.json affiliates=4
172.20.1.3: time=2026-12-11T22:45:23.481Z level=INFO msg="discovery service started" grpc=[::]:3000 http="" tls=true single_cluster=true
```

Then the test rebooted the third control plane node with `talosctl -n 172.20.1.4 reboot`. The node stopped answering 52 seconds after the request. While it was down, the other nodes still listed all four members, because every node had registered with the two instances that kept running:

```console
$ talosctl -n 172.20.1.5 get members
NODE         NAMESPACE   TYPE     ID                             VERSION   HOSTNAME                       MACHINE TYPE   OS                            ADDRESSES
172.20.1.5   cluster     Member   e2e-discovery-controlplane-1   2         e2e-discovery-controlplane-1   controlplane   HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.2","fd7c:c4ef:d898:5702:b8c6:eeff:fee6:bf45"]
172.20.1.5   cluster     Member   e2e-discovery-controlplane-2   1         e2e-discovery-controlplane-2   controlplane   HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.3","fd7c:c4ef:d898:5702:685a:a7ff:fef3:838f"]
172.20.1.5   cluster     Member   e2e-discovery-controlplane-3   1         e2e-discovery-controlplane-3   controlplane   HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.4","fd7c:c4ef:d898:5702:828:f2ff:fe87:7b9c"]
172.20.1.5   cluster     Member   e2e-discovery-worker-1         2         e2e-discovery-worker-1         worker         HeimdallOS (v1.15.0-e2e.96)   ["172.20.1.5","fd7c:c4ef:d898:5702:e4c2:c0ff:fe14:c46"]
```

The node came back about a minute and a half later with `discoveryd` running, and eight seconds after that every node again listed four members and had all its KubeSpan connections up.

[Run report](/reports/2026-12-11-in-cluster-discovery/) with the scenario and checks that did not run.

A later [candidate report](/reports/2026-12-13-discovery-candidate/) records a successful two-node BIOS QEMU run on v1.15.0-e2e.165, including integration, branding and nodeapi checks, plus hosted security checks. That run does not replace the three-control-plane discovery/KubeSpan recording above, and it does not establish that the complete unit build or a release passed.

![The checks above, recorded during the test](discovery.gif)

Recording: [discovery.cast](discovery.cast).

## Check that no node contacted discovery.talos.dev

The DNS capture started before the nodes booted and stopped after the last check. No query in it asks for `discovery.talos.dev`; the nodes looked up only the time server and the registries that serve their images. Every query appears twice in the capture, once on the interface of the node and once on the bridge:

```console
$ grep -c 'discovery.talos.dev' dns.txt
0
$ grep -oE 'A{1,4}\? [^ ]+' dns.txt | awk '{print $2}' | sort | uniq -c | sort -rn
  52 time.cloudflare.com.
  44 us-south1-docker.pkg.dev.
  44 registry.k8s.io.
  44 cdn.registry.k8s.io.
  42 ghcr.io.
  32 pkg-containers.githubusercontent.com.
```

## Use configuration from the Talos talosctl

If you generate the machine configuration with the `talosctl` of Talos Linux, the configuration points the nodes at `discovery.talos.dev`, and a HeimdallOS node uses the endpoint that its configuration names ([HeimdallOS/heimdall#53](https://github.com/HeimdallOS/heimdall/issues/53)). Pass a patch that replaces the endpoint of the document named `default` with the host of your cluster endpoint on port 3000. We checked it with the Talos `talosctl` v1.14.7:

```console
$ talosctl gen config my-cluster https://10.5.0.2:6443 --with-kubespan --output-dir plain
generating PKI and tokens
Created plain/controlplane.yaml
Created plain/worker.yaml
Created plain/talosconfig
$ grep -A2 "kind: DiscoveryServiceConfig" plain/controlplane.yaml
kind: DiscoveryServiceConfig
name: default # Name of the discovery service configuration.
endpoint: https://discovery.talos.dev/ # Discovery service endpoint to use.
$ cat in-cluster-discovery.yaml
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: default
endpoint: https://10.5.0.2:3000/
$ talosctl gen config my-cluster https://10.5.0.2:6443 --with-kubespan --config-patch @in-cluster-discovery.yaml --output-dir patched
generating PKI and tokens
Created patched/controlplane.yaml
Created patched/worker.yaml
Created patched/talosconfig
$ grep -A2 "kind: DiscoveryServiceConfig" patched/controlplane.yaml patched/worker.yaml
patched/worker.yaml:kind: DiscoveryServiceConfig
patched/worker.yaml-name: default # Name of the discovery service configuration.
patched/worker.yaml-endpoint: https://10.5.0.2:3000/ # Discovery service endpoint to use.
patched/controlplane.yaml:kind: DiscoveryServiceConfig
patched/controlplane.yaml-name: default # Name of the discovery service configuration.
patched/controlplane.yaml-endpoint: https://10.5.0.2:3000/ # Discovery service endpoint to use.
```

The patched configuration carries the same endpoint that the HeimdallOS `talosctl` writes, so the control plane nodes start `discoveryd` and every node uses it. `talosctl cluster create` takes the same patch with `--config-patch`.

## Move an existing cluster

An upgrade to HeimdallOS keeps the machine configuration, so a cluster created with Talos keeps the endpoint it had, usually `discovery.talos.dev`, and runs no `discoveryd`. On a cluster with KubeSpan, do not replace that endpoint in one step: a node whose only endpoint does not answer yet drops every other member and every KubeSpan peer, as [HeimdallOS/heimdall#54](https://github.com/HeimdallOS/heimdall/issues/54) describes. Switch in two steps instead, so that every node always has a discovery service that answers.

First, add the in-cluster endpoint as a second document and keep the old one. With the cluster endpoint `https://10.5.0.2:6443`, the patch for every node is:

```yaml
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: in-cluster
endpoint: https://10.5.0.2:3000/
```

Apply it to all nodes with `talosctl patch mc --patch @add-in-cluster.yaml`. The control plane nodes start `discoveryd` when the configuration changes, without a reboot. Check on each control plane node that `talosctl service discoveryd` reports `Running` and `OK`, and on each node that `talosctl get affiliates --namespace cluster-raw` lists a `service/` record for every other node.

Then remove the old endpoint from all nodes:

```yaml
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: default
$patch: delete
```

If the cluster runs the discovery service as a static pod from the [recipe for Talos](https://github.com/HeimdallOS/discovery-service/blob/main/docs/talos-in-cluster.md), remove the static pod before the first step, because `discoveryd` uses the same port. The [migration guide](/docs/how-to/move-from-talos/#switch-discovery-to-the-cluster-itself) shows the same two-step order with that recipe on a cluster of four nodes, where a client sent a request every second during the switch and none of them failed.

## Turn it off

`talosctl gen config --in-cluster-discovery=false` writes no discovery endpoint, and no node runs `discoveryd`. To use another discovery service, set its endpoint in the `DiscoveryServiceConfig` document named `default`; a control plane node runs `discoveryd` only while one of its endpoints is the in-cluster address, so the service stops when you change the endpoint.

## Troubleshooting

If `talosctl service` does not list `discoveryd` on a control plane node, check the endpoints that the node uses with `talosctl get discoveryconfigs -o yaml`. One of them must be the host of the cluster endpoint on port 3000; an endpoint with another host name or IP address for the same machine does not start the service.

If the service runs but other nodes do not receive `service/` records, check that they can reach port 3000 on the control plane nodes. When the ingress firewall of HeimdallOS is enabled, `talosctl gen config` adds a rule that opens this port to the cluster subnets; a firewall outside the nodes needs the same rule.

## Frequently asked questions

**Can someone outside the cluster read the records?** Anyone who reaches port 3000 can read the encrypted records of the cluster, as with the hosted service. The records are encrypted by the nodes with a key derived from the cluster secret, which `discoveryd` never has, and each instance refuses records for any other cluster.

**What happens when all control plane nodes are down?** No node can register or receive new records. The KubeSpan connections that are already up stay up, because WireGuard does not use the discovery service, and new nodes join once a control plane node is back.

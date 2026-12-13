---
title: Connect nodes across networks with KubeSpan
description: Enable KubeSpan, the WireGuard mesh between the nodes of a cluster, with your own discovery service, and check that every peer is up.
weight: 50
---
KubeSpan connects every node of a cluster to every other node with an encrypted WireGuard tunnel. You need it when the nodes do not share one private network: some run in a data center and some in a cloud, or the nodes sit behind NAT in different offices, and traffic between them must be encrypted without a VPN you set up by hand. Each node generates a WireGuard key, publishes its public key and addresses through a discovery service, learns the other nodes from the same service, and builds a tunnel to each of them. Node-to-node traffic then goes through the tunnels.

This guide enables KubeSpan on a running cluster and uses the [HeimdallOS discovery service](https://github.com/HeimdallOS/discovery-service), which you run yourself; HeimdallOS does not send cluster data to a third-party service by default.

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff), nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8` and the discovery service image `ghcr.io/heimdallos/discovery-service:latest`. All output on this page comes from that run; the recording is [kubespan.cast](kubespan.cast).

## Before you start

You need a running cluster and `talosctl` access to it, and a machine for the discovery service that every node can reach. In this guide the cluster runs in QEMU, as in the [first cluster tutorial](/docs/tutorials/first-cluster/), the nodes are `10.5.0.2` to `10.5.0.5`, and the discovery service runs in Docker on the QEMU host, `10.5.0.1`. The nodes must also reach each other on UDP port 51820, the WireGuard port, at least in one direction: a node behind NAT can still connect when the other side accepts the connection.

## Run the discovery service

```console
$ docker run -d --name discovery -p 3000:3000 ghcr.io/heimdallos/discovery-service:latest
Unable to find image 'ghcr.io/heimdallos/discovery-service:latest' locally
latest: Pulling from heimdallos/discovery-service
...
Status: Downloaded newer image for ghcr.io/heimdallos/discovery-service:latest
802cc5e08e9ecef27e93c22e16cb091c3f56a6313229b39b4358246e5debec58
```

Each node encrypts what it publishes with the discovery key of the cluster, so the service stores node addresses and keys that it cannot read. This test instance listens on plain HTTP; in production, put it behind TLS.

## Enable KubeSpan on every node

Two documents do this. [DiscoveryServiceConfig](/docs/reference/configuration/cluster/discoveryserviceconfig/) points the node at the discovery service, and [KubeSpanConfig](/docs/reference/configuration/network/kubespanconfig/) turns the mesh on. Apply them to all nodes at once, because a node without KubeSpan cannot talk to the tunnel of the others:

```console
$ cat kubespan.yaml
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: lab
endpoint: http://10.5.0.1:3000/
---
apiVersion: v1alpha1
kind: KubeSpanConfig
enabled: true
$ ALL=10.5.0.2,10.5.0.3,10.5.0.4,10.5.0.5
$ talosctl -n $ALL patch machineconfig --patch @kubespan.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.3
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.4
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

The `http://` scheme makes the node connect without TLS. A node reads the discovery key from the [DiscoveryIdentityConfig](/docs/reference/configuration/cluster/discoveryidentityconfig/) document that `talosctl gen config` put into every configuration of the cluster, so no extra secret is needed.

## Check the members and the tunnels

Half a minute later every node knows the others through the discovery service:

```console
$ sleep 30; talosctl -n 10.5.0.5 get members
NODE       NAMESPACE   TYPE     ID                   VERSION   HOSTNAME             MACHINE TYPE   OS                           ADDRESSES
10.5.0.5   cluster     Member   cfg-controlplane-1   2         cfg-controlplane-1   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.2","fd0c:aadb:1e0:3202:18cf:84ff:fea4:8ce9"]
10.5.0.5   cluster     Member   cfg-controlplane-2   2         cfg-controlplane-2   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.3","10.5.0.50","fd0c:aadb:1e0:3202:682f:c1ff:fe6a:913b"]
10.5.0.5   cluster     Member   cfg-controlplane-3   2         cfg-controlplane-3   controlplane   HeimdallOS (v1.15.0-dev.8)   ["10.5.0.4","fd0c:aadb:1e0:3202:8c53:cbff:fe5a:68c"]
10.5.0.5   cluster     Member   cfg-worker-1         2         cfg-worker-1         worker         HeimdallOS (v1.15.0-dev.8)   ["10.5.0.5","172.16.100.5","fd0c:aadb:1e0:3202:74d7:edff:fe20:bec7"]
```

The addresses `10.5.0.50` and `172.16.100.5` are the shared virtual IP and the VLAN address that the [networking guide](/docs/how-to/networking/) added on the same cluster. The `fd0c:...` address of each member is its address inside the mesh. The node's own WireGuard identity holds that address and the public key:

```console
$ talosctl -n 10.5.0.5 get kubespanidentities
NODE       NAMESPACE   TYPE               ID      VERSION   ADDRESS                                      PUBLICKEY
10.5.0.5   kubespan    KubeSpanIdentity   local   1         fd0c:aadb:1e0:3202:74d7:edff:fe20:bec7/128   kSUNYB65Ilma1LJI9vUoMq0ML8IpHTNEgO+lQbTByn0=
```

The peer status shows one tunnel for each other node, the endpoint the node reached it at, and the bytes received and sent. `up` means that the peers completed a WireGuard handshake recently:

```console
$ talosctl -n 10.5.0.5 get kubespanpeerstatuses
NODE       NAMESPACE   TYPE                 ID                                             VERSION   LABEL                ENDPOINT         STATE   RX       TX
10.5.0.5   kubespan    KubeSpanPeerStatus   +vDDblvg5HwSIAxX/4GPgzFfUvT6kL/P6SDCtHzn3Rg=   4         cfg-controlplane-2   10.5.0.3:51820   up      117124   101052
10.5.0.5   kubespan    KubeSpanPeerStatus   2T1MJDrppTOxzojqyWoj9VSDUyGk/liDMt2OTeNZXW8=   4         cfg-controlplane-1   10.5.0.2:51820   up      222552   221476
10.5.0.5   kubespan    KubeSpanPeerStatus   9ULnxrXzUkzaFfxavdkt/8p01kI9E3haDmlsuGopnQI=   3         cfg-controlplane-3   10.5.0.4:51820   up      31084    229412
```

The tunnel is a WireGuard interface named `kubespan`, and the node routes traffic to the other nodes through it with a separate routing table, number 180:

```console
$ talosctl -n 10.5.0.5 get links kubespan
NODE       NAMESPACE   TYPE         ID         VERSION   ALIAS   TYPE    KIND        HW ADDR   OPER STATE   LINK STATE
10.5.0.5   network     LinkStatus   kubespan   3                 nohdr   wireguard             unknown      false
$ talosctl -n 10.5.0.5 get routes | grep kubespan | head
10.5.0.5   network     RouteStatus   180/inet4///1                                                        1                                                                   kubespan    1
10.5.0.5   network     RouteStatus   180/kubespan/inet6///1                                               1                                                                   kubespan    1
10.5.0.5   network     RouteStatus   kubespan/inet6//fd0c:aadb:1e0:3202::/64/256                          1         fd0c:aadb:1e0:3202::/64                                   kubespan    256
10.5.0.5   network     RouteStatus   local/kubespan/inet6//fd0c:aadb:1e0:3202:74d7:edff:fe20:bec7/128/0   1         fd0c:aadb:1e0:3202:74d7:edff:fe20:bec7/128                kubespan    0
10.5.0.5   network     RouteStatus   local/kubespan/inet6//fd0c:aadb:1e0:3202::/128/0                     1         fd0c:aadb:1e0:3202::/128                                  kubespan    0
10.5.0.5   network     RouteStatus   local/kubespan/inet6//ff00::/8/256                                   1         ff00::/8                                                  kubespan    256
```

The operational state `unknown` is normal for a WireGuard interface, which has no carrier of its own. The discovery service log shows that it runs without TLS:

```console
$ docker logs discovery 2>&1 | tail -5
{"time":"2026-12-11T13:46:14.808371361Z","level":"INFO","msg":"starting discovery-service","version":"main"}
{"time":"2026-12-11T13:46:14.8103603Z","level":"INFO","msg":"discovery service started","grpc":"[::]:3000","http":":2122","tls":false,"single_cluster":false}
```

![Enabling KubeSpan and checking the peers, played at twice the real speed](kubespan.gif)

## Choose what goes through the tunnels

By default KubeSpan carries traffic between node addresses. The [KubeSpanConfig](/docs/reference/configuration/network/kubespanconfig/) reference describes the fields that change this: `advertiseKubernetesNetworks` also routes the pod networks of each node through the tunnels, which you need when your CNI does not encrypt or tunnel pod traffic itself, and `allowDownPeerBypass` sends traffic outside the tunnel to a peer whose tunnel is down, choosing connectivity over encryption. When a node has addresses that its peers should not try, such as addresses of a private network the others cannot reach, exclude them with `filters.endpoints`. When a NAT device forwards a port to the node, the node cannot see that mapping; announce the forwarded address and port in [KubeSpanEndpointsConfig](/docs/reference/configuration/network/kubespanendpointsconfig/).

## Turn KubeSpan off

Apply a patch with `KubeSpanConfig` and `enabled: false` to all nodes at the same time, so that no node keeps sending traffic into a tunnel the others have closed. Remove the `DiscoveryServiceConfig` document with `$patch: delete` if the nodes should stop using the discovery service as well.


---
title: Serve node metrics to Prometheus
description: Let every HeimdallOS node serve CPU, memory, disk, network and service metrics on port 9100 under the names of node-exporter, and scrape them with Prometheus.
weight: 175
verified: v1.15.0-e2e.315, 2026-12-31
---
A HeimdallOS node can serve the metrics of its operating system itself. You add one document to the machine configuration, and the node answers `/metrics` with CPU, memory, disk, filesystem, network and clock metrics. They have the same names as in node-exporter, so existing dashboards and alerts keep working. You do not need a privileged DaemonSet with the host network and the root filesystem of the node for them.

The server is a small process of its own, `metricsd`. It runs without privileges, and it closes every connection that does not come from a subnet you list. It speaks plain HTTP, so anyone who can read the traffic on that network can read the metrics.

We recorded this page on 31 December 2026 on a cluster of three control plane nodes (172.20.1.2 to 172.20.1.4) and one worker (172.20.1.5) in QEMU, running a test build of HeimdallOS and Kubernetes v1.38.0. `NodeMetricsConfig` ships in the first release after [HeimdallOS/heimdall#219](https://github.com/HeimdallOS/heimdall/pull/219).

## Before you start

You need `talosctl` with an `os:admin` `talosconfig`, and `kubectl`. Port 9100 must be free on the nodes. The node-exporter of kube-prometheus-stack uses the same port on the host network, so switch it off in the chart or choose another port here.

Find out two subnets: the pod subnet of the cluster, which is `10.244.0.0/16` by default, and the subnet of the nodes.

If the nodes use the ingress firewall of HeimdallOS, that is, a [NetworkDefaultActionConfig](/docs/reference/configuration/network/networkdefaultactionconfig/) with `ingress: block`, the firewall drops connections to port 9100 before they reach `metricsd`. HeimdallOS does not open the port by itself, so add a [NetworkRuleConfig](/docs/reference/configuration/network/networkruleconfig/) for the same subnets together with the document below:

```yaml
apiVersion: v1alpha1
kind: NetworkRuleConfig
name: ingress-node-metrics
portSelector:
  ports:
    - 9100
  protocol: tcp
ingress:
  - subnet: 10.244.0.0/16
  - subnet: 172.20.1.0/24
```

Our cluster had no ingress firewall, so the recordings on this page do not include this rule.

## Turn the metrics on

Write the document to a file. `[::]:9100` listens on all IPv4 and IPv6 addresses of the node:

```console
$ cat node-metrics.yaml
apiVersion: v1alpha1
kind: NodeMetricsConfig
listenAddresses:
  - "[::]:9100"
allowedSubnets:
  - 10.244.0.0/16
  - 172.20.1.0/24
```

Apply it to all nodes. They do not reboot:

```console
$ talosctl -n 172.20.1.2,172.20.1.3,172.20.1.4,172.20.1.5 patch machineconfig --patch @node-metrics.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 172.20.1.2
Applied configuration without a reboot
...
$ talosctl -n 172.20.1.5 service metricsd
NODE     172.20.1.5
ID       metricsd
STATE    Running
HEALTH   OK
EVENTS   [Running]: Health check successful (8s ago)
         [Running]: Process Process(["/usr/bin/metricsd" "--listen=[::]:9100" "--allow=10.244.0.0/16" "--allow=172.20.1.0/24"]) started with PID 4078 (8s ago)
         ...
```

Our workstation is in the subnet of the nodes, so it can read the metrics with `curl`:

```console
$ curl -s http://172.20.1.5:9100/metrics | grep -E '^(node_load1|node_memory_MemAvailable_bytes|heimdall_service_healthy)'
heimdall_service_healthy{name="apid.service"} 1
heimdall_service_healthy{name="auditd.service"} 1
heimdall_service_healthy{name="containerd.service"} 1
heimdall_service_healthy{name="cri.service"} 1
heimdall_service_healthy{name="kubelet.service"} 1
...
node_load1 0.51
node_load15 0.25
node_memory_MemAvailable_bytes 2.238476288e+09
```

`heimdall_service_healthy` has no counterpart in node-exporter. It is 1 while the health check of a HeimdallOS service succeeds. The state of the services is also there as `node_systemd_unit_state`, the metric that node-exporter has for systemd units.

## Why the node subnet is in the list

Prometheus runs in a pod, so the pod subnet looks sufficient. We tried that first, with `10.244.0.0/16` as the only entry, and Prometheus reached one node of four:

```console
$ kubectl -n monitoring exec deploy/prometheus -- promtool query instant http://localhost:9090 up
up{instance="e2e-qemu-controlplane-1", job="nodes"} => 0 @[1798715387.559]
up{instance="e2e-qemu-controlplane-3", job="nodes"} => 0 @[1798715387.559]
up{instance="e2e-qemu-worker-1", job="nodes"} => 1 @[1798715387.559]
up{instance="e2e-qemu-controlplane-2", job="nodes"} => 0 @[1798715387.559]
```

The one it reached is the node it ran on. When a pod connects to another node, Flannel replaces the address of the pod with the address of its node, and `metricsd` on the other side closes the connection. With another network plugin or other settings the pod address may arrive unchanged. If you are not sure, list both subnets.

A client outside the listed subnets sees a closed connection and no HTTP answer:

```console
$ curl -sS --max-time 5 http://172.20.1.5:9100/metrics
curl: (56) Recv failure: Connection reset by peer
```

Recording: [metrics-pods-only.cast](metrics-pods-only.cast).

## Scrape the nodes

Prometheus can take the list of nodes from Kubernetes. It needs a service account that may read nodes, and a rule that replaces the kubelet port in the address with 9100. This is the part of our [prometheus.yaml](prometheus.yaml) that matters:

```yaml
scrape_configs:
  - job_name: nodes
    kubernetes_sd_configs:
      - role: node
    relabel_configs:
      - source_labels: [__meta_kubernetes_node_address_InternalIP]
        target_label: __address__
        replacement: ${1}:9100
```

The relabeling rule appends `:9100` to the address, which works for an IPv4 address. An IPv6 address needs square brackets, because `fd00::5:9100` is not a valid address with a port. If your nodes have IPv6 InternalIP addresses, add a second rule after the first one. It matches only addresses with a colon and puts them in brackets, so `fd00::5` becomes `[fd00::5]:9100`:

```yaml
      - source_labels: [__meta_kubernetes_node_address_InternalIP]
        regex: (.*:.*)
        target_label: __address__
        replacement: '[${1}]:9100'
```

Our nodes had IPv4 addresses, so the recording uses the first rule alone. We checked both rules with the relabeling code of Prometheus v0.317.0: they turn `172.20.1.5` into `172.20.1.5:9100` and `fd00:10:5::5` into `[fd00:10:5::5]:9100`.

The whole file also holds the service account, the cluster role and a small Deployment for a test. We created the namespace `monitoring`, applied the file and asked Prometheus for the state of its targets a minute later:

```console
$ kubectl apply -f prometheus.yaml
serviceaccount/prometheus created
clusterrole.rbac.authorization.k8s.io/prometheus-nodes created
clusterrolebinding.rbac.authorization.k8s.io/prometheus-nodes created
configmap/prometheus created
deployment.apps/prometheus created
$ kubectl -n monitoring rollout status deploy/prometheus --timeout=5m
deployment "prometheus" successfully rolled out
$ kubectl -n monitoring exec deploy/prometheus -- promtool query instant http://localhost:9090 up
up{instance="e2e-qemu-controlplane-3", job="nodes"} => 1 @[1798715474.07]
up{instance="e2e-qemu-worker-1", job="nodes"} => 1 @[1798715474.07]
up{instance="e2e-qemu-controlplane-2", job="nodes"} => 1 @[1798715474.07]
up{instance="e2e-qemu-controlplane-1", job="nodes"} => 1 @[1798715474.07]
```

All four nodes are up. Queries written for node-exporter work as they are, for example the share of free memory:

```console
$ kubectl -n monitoring exec deploy/prometheus -- promtool query instant http://localhost:9090 'node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes'
{instance="e2e-qemu-controlplane-3", job="nodes"} => 0.6305514706878015 @[1798715479.784]
{instance="e2e-qemu-worker-1", job="nodes"} => 0.7310226040187029 @[1798715479.784]
{instance="e2e-qemu-controlplane-2", job="nodes"} => 0.6244471887533887 @[1798715479.784]
{instance="e2e-qemu-controlplane-1", job="nodes"} => 0.6253869340201328 @[1798715479.784]
```

An alert on `heimdall_service_healthy == 0` tells you about a HeimdallOS service that fails its health check. On our healthy cluster the query returned nothing.

![Turning the metrics on, reading them with curl and scraping all four nodes, pauses shortened to three seconds](metrics.gif)

Recording: [metrics.cast](metrics.cast).

## Undo

Delete the document from the machine configuration. The node stops the server and closes the port:

```console
$ cat node-metrics-off.yaml
apiVersion: v1alpha1
kind: NodeMetricsConfig
$patch: delete
$ talosctl -n 172.20.1.2,172.20.1.3,172.20.1.4,172.20.1.5 patch machineconfig --patch @node-metrics-off.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 172.20.1.2
Applied configuration without a reboot
...
$ talosctl -n 172.20.1.5 service metricsd
service "metricsd" is not registered on any nodes
$ curl -sS --max-time 5 http://172.20.1.5:9100/metrics
curl: (7) Failed to connect to 172.20.1.5 port 9100 after 0 ms: Could not connect to server
```

Recording: [metrics-off.cast](metrics-off.cast).

## Troubleshooting

`Connection reset by peer`, or `EOF` as the last error of a target in Prometheus
: The address of the client is not in `allowedSubnets`. For a pod on another node this is usually the address of its node, as described above.

`Could not connect to server`
: Nothing listens on the port. Check `talosctl -n <node> service metricsd`. If the service is not registered, the node does not have the document.

The node rejects the document because of the port
: `metricsd` runs without privileges, so it cannot use ports below 1024.

The node rejects the document with `listenAddresses: 0.0.0.0:9100 and [::]:9100 overlap, [::]:9100 alone serves all IPv4 and IPv6 addresses`
: On HeimdallOS, `[::]:9100` already accepts connections on every IPv4 and IPv6 address of the node, so a second address with the same port next to it, such as `0.0.0.0:9100`, would listen on that port twice. Keep only `[::]:9100`, or list specific addresses without `[::]` and `0.0.0.0`. The message names the two addresses from your document.

Connections time out instead of being reset
: The ingress firewall of the node drops them. Add the `NetworkRuleConfig` from [Before you start](#before-you-start).

The metrics of the kubelet, etcd and the Kubernetes control plane are separate endpoints. [Monitor a cluster with Prometheus](/docs/how-to/monitor-with-prometheus/) shows how to open them.

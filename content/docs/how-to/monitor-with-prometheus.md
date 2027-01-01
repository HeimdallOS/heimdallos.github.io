---
title: Monitor a cluster with Prometheus
description: Install kube-prometheus-stack with Helm and make the node, etcd and Kubernetes control plane metrics of HeimdallOS reachable for it.
weight: 170
---
kube-prometheus-stack is the common way to monitor a Kubernetes cluster: one Helm chart installs Prometheus, Grafana with ready dashboards, node-exporter on every node and kube-state-metrics. It works on HeimdallOS, but by default four of its targets cannot be scraped. etcd, kube-controller-manager, kube-scheduler and kube-proxy serve their metrics only on the loopback address of the node, which a pod cannot reach. This page shows how to open them in the machine configuration, how to install the chart, and how to check that every target is scraped.

We recorded this on 11 December 2026 on a cluster of three control plane nodes (10.5.0.2 to 10.5.0.4) and one worker (10.5.0.5) running HeimdallOS v1.15.0-dev.7 and Kubernetes v1.37.1, with Helm v4.3.3.

HeimdallOS nodes can also serve their operating system metrics themselves, without node-exporter. [Serve node metrics to Prometheus](/docs/how-to/node-metrics/) describes that.

## Before you start

You need `talosctl` with an `os:admin` `talosconfig`, `kubectl` and `helm`. The metrics ports opened below are plain HTTP for etcd and kube-proxy and HTTPS with authentication for the controller manager and the scheduler. They are reachable on the node addresses, so make sure your network does not expose the control plane nodes to untrusted clients.

## Open the metrics endpoints

The settings of the control plane components live in separate documents of the machine configuration: `KubeControllerManagerConfig`, `KubeSchedulerConfig`, `EtcdMemberConfig` and `KubeProxyConfig`. One patch file sets all four:

```console
$ cat metrics-cp.yaml
apiVersion: v1alpha1
kind: KubeControllerManagerConfig
extraArgs:
  bind-address: 0.0.0.0
---
apiVersion: v1alpha1
kind: KubeSchedulerConfig
extraArgs:
  bind-address: 0.0.0.0
---
apiVersion: v1alpha1
kind: EtcdMemberConfig
extraArgs:
  listen-metrics-urls: http://0.0.0.0:2381
---
apiVersion: v1alpha1
kind: KubeProxyConfig
config:
  metricsBindAddress: 0.0.0.0:10249
```

Apply it to one control plane node at a time and wait until the cluster is healthy before the next one. The change restarts etcd on the node. In our first attempt we patched all three nodes in one command, every etcd member restarted at once, and the next `kubectl` call failed with `etcdserver: request timed out`.

```console
$ talosctl -n 10.5.0.2 patch machineconfig --patch @metrics-cp.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
Applied configuration without a reboot
$ sleep 30; talosctl -n 10.5.0.2 health --wait-timeout 10m 2>&1 | tail -n 1
waiting for all k8s nodes to report schedulable: OK
$ talosctl -n 10.5.0.3 patch machineconfig --patch @metrics-cp.yaml
...
$ talosctl -n 10.5.0.4 patch machineconfig --patch @metrics-cp.yaml
...
```

kube-proxy runs as a DaemonSet from the manifests that the cluster was bootstrapped with. A node applies these manifests once and does not update them when the configuration changes, so the new kube-proxy setting reaches the cluster only through `talosctl upgrade-k8s`. Run it with the version the cluster already has; it then changes only what differs:

```console
$ talosctl -n 10.5.0.2 upgrade-k8s --to 1.37.1
automatically detected the lowest Kubernetes version 1.37.1
discovered controlplane nodes ["10.5.0.2" "10.5.0.3" "10.5.0.4"]
discovered worker nodes ["10.5.0.5"]
...
updating manifests
 < configured DaemonSet/kube-system/kube-proxy
--- a/apps/v1.DaemonSet/kube-system/kube-proxy
+++ b/apps/v1.DaemonSet/kube-system/kube-proxy
...
       - configMap:
           defaultMode: 420
+          name: kube-proxy-config-0e93f17283e810b8
-          name: kube-proxy-config-2705c1c54a3ffec7
         name: config
...
 < deleted ConfigMap/kube-system/kube-proxy-config-2705c1c54a3ffec7
...
waiting for kubernetes objects to be fully reconciled
done
$ kubectl -n kube-system rollout status daemonset/kube-proxy --timeout=5m
daemon set "kube-proxy" successfully rolled out
```

We also tried `extraArgs` with `metrics-bind-address` for kube-proxy. The node accepted it but printed `WARNING: extra arguments for kube-proxy may not work as expected, please use configuration instead`, so use the `config` field as above.

## Install kube-prometheus-stack

node-exporter needs the host network and host process namespace, which the default Pod Security level of HeimdallOS does not allow. Give the namespace the `privileged` level:

```console
$ kubectl create namespace monitoring
namespace/monitoring created
$ kubectl label namespace monitoring pod-security.kubernetes.io/enforce=privileged
namespace/monitoring labeled
```

The chart cannot discover where etcd, the controller manager and the scheduler run, because on HeimdallOS they are static pods on the host network. Give it the addresses of the control plane nodes and the ports:

```console
$ cat kps-values.yaml
alertmanager:
  enabled: false
grafana:
  adminPassword: heimdall-demo
prometheus:
  prometheusSpec:
    retention: 1d
    scrapeInterval: 30s
kubeEtcd:
  endpoints: [10.5.0.2, 10.5.0.3, 10.5.0.4]
  service:
    port: 2381
    targetPort: 2381
kubeControllerManager:
  endpoints: [10.5.0.2, 10.5.0.3, 10.5.0.4]
  serviceMonitor:
    https: true
    insecureSkipVerify: true
kubeScheduler:
  endpoints: [10.5.0.2, 10.5.0.3, 10.5.0.4]
  serviceMonitor:
    https: true
    insecureSkipVerify: true
$ helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
"prometheus-community" has been added to your repositories
$ helm install kps prometheus-community/kube-prometheus-stack --namespace monitoring --values kps-values.yaml --wait --timeout 15m
NAME: kps
...
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
...
$ kubectl -n monitoring get pods -o wide
NAME                                                  READY   STATUS    RESTARTS   AGE   IP            NODE                 NOMINATED NODE   READINESS GATES
kps-grafana-5f89dd464b-qlshk                          3/3     Running   0          38s   10.244.4.9    ops-worker-1         <none>           <none>
kps-kube-prometheus-stack-operator-597c48dc56-5lggp   1/1     Running   0          38s   10.244.4.8    ops-worker-1         <none>           <none>
kps-kube-state-metrics-5cd88566fb-tlzpw               1/1     Running   0          38s   10.244.4.7    ops-worker-1         <none>           <none>
kps-prometheus-node-exporter-5fvj8                    1/1     Running   0          39s   10.5.0.5      ops-worker-1         <none>           <none>
kps-prometheus-node-exporter-9l8rd                    1/1     Running   0          39s   10.5.0.3      ops-controlplane-2   <none>           <none>
kps-prometheus-node-exporter-l8d8c                    1/1     Running   0          39s   10.5.0.4      ops-controlplane-3   <none>           <none>
kps-prometheus-node-exporter-zfvr9                    1/1     Running   0          39s   10.5.0.2      ops-controlplane-1   <none>           <none>
prometheus-kps-kube-prometheus-stack-prometheus-0     2/2     Running   0          34s   10.244.4.10   ops-worker-1         <none>           <none>
```

Alertmanager is disabled here to keep the example small; keep it enabled in production and configure where alerts go. Set the Grafana password from a Secret rather than in a values file you commit.

## Check that every target is scraped

Forward the Prometheus port and ask it for the state of its targets:

```console
$ setsid nohup kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & sleep 5
$ curl -s localhost:9090/api/v1/targets | jq -r '.data.activeTargets[] | [.labels.job, .labels.instance, .health] | @tsv' | sort | column -t
apiserver                             10.5.0.2:6443     up
apiserver                             10.5.0.3:6443     up
apiserver                             10.5.0.4:6443     up
coredns                               10.244.0.2:9153   up
coredns                               10.244.2.2:9153   up
kps-grafana                           10.244.4.9:3000   up
kps-kube-prometheus-stack-operator    10.244.4.8:10250  up
kps-kube-prometheus-stack-prometheus  10.244.4.10:8080  up
kps-kube-prometheus-stack-prometheus  10.244.4.10:9090  up
kube-controller-manager               10.5.0.2:10257    up
kube-controller-manager               10.5.0.3:10257    up
kube-controller-manager               10.5.0.4:10257    up
kube-etcd                             10.5.0.2:2381     up
kube-etcd                             10.5.0.3:2381     up
kube-etcd                             10.5.0.4:2381     up
kube-proxy                            10.5.0.2:10249    up
kube-proxy                            10.5.0.3:10249    up
kube-proxy                            10.5.0.4:10249    up
kube-proxy                            10.5.0.5:10249    up
kube-scheduler                        10.5.0.2:10259    up
kube-scheduler                        10.5.0.3:10259    up
kube-scheduler                        10.5.0.4:10259    up
kube-state-metrics                    10.244.4.7:8080   up
kubelet                               10.5.0.2:10250    up
...
node-exporter                         10.5.0.2:9100     up
node-exporter                         10.5.0.3:9100     up
node-exporter                         10.5.0.4:9100     up
node-exporter                         10.5.0.5:9100     up
```

Every target is `up`. Before we opened the endpoints, the same query listed the controller manager, the scheduler, etcd and kube-proxy targets as `down`. Two queries show that the data is real: the share of free memory on each node from node-exporter, and whether each etcd member sees a leader:

```console
$ curl -s localhost:9090/api/v1/query --data-urlencode 'query=node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes' | jq -r '.data.result[] | [.metric.instance, (.value[1] | tonumber * 100 | floor | tostring) + "%"] | @tsv'
10.5.0.5:9100	61%
10.5.0.2:9100	43%
10.5.0.4:9100	47%
10.5.0.3:9100	49%
$ curl -s localhost:9090/api/v1/query --data-urlencode 'query=etcd_server_has_leader' | jq -r '.data.result[] | [.metric.instance, .value[1]] | @tsv'
10.5.0.3:2381	1
10.5.0.2:2381	1
10.5.0.4:2381	1
```

![Opening the metrics endpoints, installing the chart and checking the targets, pauses shortened to three seconds](monitoring.gif)

Recording: [monitoring.cast](monitoring.cast).

## The dashboards

Grafana comes with dashboards for the nodes, etcd and Kubernetes. We opened them through `kubectl -n monitoring port-forward svc/kps-grafana 3000:80` a few minutes after the installation. The etcd dashboard shows all three members:

![The etcd dashboard in Grafana with three members up](grafana-etcd.png)

The node dashboard shows CPU, memory and disks of a node from node-exporter, including the HeimdallOS mounts such as `/etc/cni` and `/etc/kubernetes`:

![The node-exporter dashboard for the first control plane node](grafana-nodes.png)

The cluster dashboard sums CPU and memory by namespace:

![The Kubernetes compute resources dashboard for the whole cluster](grafana-cluster.png)

## Troubleshooting

The controller manager, scheduler or etcd targets are `down` with `connection refused`
: The component still listens on the loopback address. Check the documents with `talosctl -n <node> get machineconfig v1alpha1 -o jsonpath='{.spec}'` and look for `bind-address` and `listen-metrics-urls`.

The kube-proxy targets stay `down` after the patch
: The DaemonSet still uses the old ConfigMap. Run `talosctl upgrade-k8s` with the current version, as above.

`etcdserver: request timed out` right after the patch
: etcd restarted on several control plane nodes at once. Wait until `talosctl health` passes, and patch one node at a time.

node-exporter pods are not created, and the DaemonSet reports a PodSecurity violation
: The `monitoring` namespace does not have the `privileged` Pod Security level.

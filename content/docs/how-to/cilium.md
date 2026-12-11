---
title: Choose a CNI and install Cilium without kube-proxy
description: See the flannel and kube-proxy that a cluster gets by default, and create a cluster without them so that Cilium, installed with Helm, handles pod networking and services.
weight: 70
---
A CNI plugin connects pods to the network: it gives each pod an address and carries traffic between pods on different nodes. A HeimdallOS cluster comes with flannel as its CNI and with kube-proxy, which implements Kubernetes services with iptables rules. That works for most clusters. You need a different CNI when you want network policies, which flannel does not enforce, encryption between nodes, or eBPF-based service handling. This guide shows the defaults and then creates a cluster without them, with Cilium installed by Helm in their place and replacing kube-proxy as well.

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff), nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8` and the Cilium Helm chart 1.20.5. All output on this page comes from that run; the recordings are [flannel.cast](flannel.cast) and [cilium.cast](cilium.cast).

## Before you start

You need `talosctl`, `kubectl` and [Helm](https://helm.sh/docs/intro/install/). The cluster in this guide runs in QEMU and is created as in the [first cluster tutorial](/docs/tutorials/first-cluster/). The CNI is chosen when the cluster is created; this guide does not cover changing the CNI of a running cluster.

## The default: flannel and kube-proxy

A cluster created with the defaults runs both as DaemonSets, one pod on every node:

```console
$ kubectl -n kube-system get daemonsets
NAME           DESIRED   CURRENT   READY   UP-TO-DATE   AVAILABLE   NODE SELECTOR   AGE
kube-flannel   4         4         4       4            4           <none>          6m53s
kube-proxy     4         4         4       4            4           <none>          6m52s
```

The control plane nodes deploy them from two documents in their configuration. [KubeFlannelCNIConfig](/docs/reference/configuration/kubernetes/kubeflannelcniconfig/) sets how flannel carries traffic between nodes, here VXLAN on UDP port 4789, and [KubeProxyConfig](/docs/reference/configuration/kubernetes/kubeproxyconfig/) sets the kube-proxy image:

```console
$ talosctl -n 10.5.0.2 get machineconfig v1alpha1 -o jsonpath='{.spec}' | grep -B1 -A3 'kind: KubeFlannelCNIConfig'
apiVersion: v1alpha1
kind: KubeFlannelCNIConfig
backendType: vxlan
backendPort: 4789
---
$ talosctl -n 10.5.0.2 get machineconfig v1alpha1 -o jsonpath='{.spec}' | grep -A3 'kind: KubeProxyConfig'
kind: KubeProxyConfig
image: registry.k8s.io/kube-proxy:v1.38.0-rc.1
config: {}
---
```

## Create a cluster without flannel and kube-proxy

A patch for the control plane nodes removes the flannel document and turns kube-proxy off:

```console
$ cat no-cni.yaml
apiVersion: v1alpha1
kind: KubeFlannelCNIConfig
$patch: delete
---
apiVersion: v1alpha1
kind: KubeProxyConfig
enabled: false
```

With `talosctl gen config`, pass it as `--config-patch-control-plane @no-cni.yaml`. In this guide `talosctl cluster create` takes the same flag. Without a CNI the nodes cannot become `Ready`, so `--skip-k8s-node-readiness-check` tells the command not to wait for that:

```console
$ cd ~ && sudo --preserve-env=HOME talosctl cluster create dev --name cilium --controlplanes 1 --workers 1 \
    --vmlinuz-path images/vmlinuz --initrd-path images/initramfs.xz \
    --install-image ghcr.io/heimdallos/installer:v1.15.0-dev.8 \
    --cni-bundle-url https://github.com/siderolabs/talos/releases/download/v1.14.8/talosctl-cni-bundle-amd64.tar.gz \
    --with-uefi=false --skip-k8s-node-readiness-check \
    --config-patch-control-plane @patches/no-cni.yaml >/dev/null 2>&1; sudo chown -R $USER: ~/.talos ~/.kube; cd ~/patches
$ kubectl get nodes
NAME                    STATUS     ROLES           AGE   VERSION
cilium-controlplane-1   NotReady   control-plane   20s   v1.38.0-rc.1
cilium-worker-1         NotReady   <none>          20s   v1.38.0-rc.1
$ kubectl -n kube-system get pods
NAME                                            READY   STATUS    RESTARTS      AGE
coredns-55bf4867fd-jtnsd                        0/1     Pending   0             21s
coredns-55bf4867fd-qnhc8                        0/1     Pending   0             21s
kube-apiserver-cilium-controlplane-1            1/1     Running   0             13s
kube-controller-manager-cilium-controlplane-1   1/1     Running   1 (42s ago)   13s
kube-scheduler-cilium-controlplane-1            1/1     Running   1 (51s ago)   13s
```

The nodes are `NotReady` and CoreDNS waits, as expected without a CNI. There is no flannel and no kube-proxy pod.

## Install Cilium with Helm

```console
$ helm repo add cilium https://helm.cilium.io/ >/dev/null && helm search repo cilium/cilium | head -2
NAME         	CHART VERSION	APP VERSION	DESCRIPTION
cilium/cilium	1.20.5       	1.20.5     	eBPF-based Networking, Security, and Observability
$ helm install cilium cilium/cilium --namespace kube-system \
    --set ipam.mode=kubernetes \
    --set kubeProxyReplacement=true \
    --set k8sServiceHost=localhost --set k8sServicePort=7445 \
    --set cgroup.autoMount.enabled=false --set cgroup.hostRoot=/sys/fs/cgroup \
    --set securityContext.capabilities.ciliumAgent='{CHOWN,KILL,NET_ADMIN,NET_RAW,IPC_LOCK,SYS_ADMIN,SYS_RESOURCE,DAC_OVERRIDE,FOWNER,SETGID,SETUID}' \
    --set securityContext.capabilities.cleanCiliumState='{NET_ADMIN,SYS_ADMIN,SYS_RESOURCE}'
NAME: cilium
LAST DEPLOYED: Fri Dec 11 14:13:55 2026
NAMESPACE: kube-system
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
NOTES:
You have successfully installed Cilium with Hubble.
Your release version is 1.20.5.
For any further help, visit https://docs.cilium.io/en/v1.20/gettinghelp
```

Each value has a reason on HeimdallOS:

- `ipam.mode=kubernetes` makes Cilium take each node's pod range from Kubernetes, which assigns it from the pod subnet in [KubeNetworkConfig](/docs/reference/configuration/kubernetes/kubenetworkconfig/).
- `kubeProxyReplacement=true` makes Cilium implement services in eBPF, since there is no kube-proxy.
- Without kube-proxy, the service address of the Kubernetes API does not work until Cilium runs, so Cilium needs another way to reach the API. `k8sServiceHost=localhost` and `k8sServicePort=7445` point it at KubePrism, the API load balancer that every node runs on port 7445 (see [KubePrismConfig](/docs/reference/configuration/kubernetes/kubeprismconfig/)).
- The node already mounts the cgroup file system at `/sys/fs/cgroup`, so `cgroup.autoMount.enabled=false` and `cgroup.hostRoot` tell Cilium to use that mount instead of mounting its own.
- The two capability lists are the chart defaults without `SYS_MODULE`, the capability to load kernel modules, which HeimdallOS drops from the bounding set of the processes it starts, so the agent cannot have it.

When the Cilium pods are running, the nodes become `Ready`:

```console
$ kubectl -n kube-system rollout status ds/cilium --timeout=10m
Waiting for daemon set "cilium" rollout to finish: 0 of 2 updated pods are available...
Waiting for daemon set "cilium" rollout to finish: 1 of 2 updated pods are available...
daemon set "cilium" successfully rolled out
$ kubectl get nodes
NAME                    STATUS   ROLES           AGE     VERSION
cilium-controlplane-1   Ready    control-plane   2m13s   v1.38.0-rc.1
cilium-worker-1         Ready    <none>          2m13s   v1.38.0-rc.1
```

## Check that Cilium handles services

The Cilium agent reports that it replaces kube-proxy on the node interface and assigns pod addresses from the node's range:

```console
$ kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg status | grep -E 'KubeProxyReplacement|Cluster health|Controller Status|IPAM'
KubeProxyReplacement:    True   [enp0s7   10.5.0.3 fe80::60dc:20ff:fe2b:a2ed (Direct Routing)]
IPAM:                    IPv4: 4/254 allocated from 10.244.0.0/24, 
Controller Status:       24/24 healthy
Cluster health:          0/0 reachable   (2026-12-11T14:15:26Z)   (Probe interval: 0s)
```

A service is the real test, because without kube-proxy only Cilium can route its address to the pods. A deployment of two nginx pods behind a service answers a request from another pod:

```console
$ kubectl create deployment web --image=nginx:alpine --replicas=2 && kubectl expose deployment web --port 80 && kubectl rollout status deployment/web --timeout=5m
deployment.apps/web created
service/web exposed
Waiting for deployment "web" rollout to finish: 0 of 2 updated replicas are available...
deployment "web" successfully rolled out
$ kubectl run curl --image=curlimages/curl:8.11.1 --restart=Never --rm -i --command -- curl -s -o /dev/null -w '%{http_code}\n' http://web.default.svc.cluster.local
200
...
pod "curl" deleted from default namespace
```

The service name resolved through CoreDNS and the request reached nginx, which answered `200`. `kubectl` also printed warnings that the pods would violate the `restricted` Pod Security standard, which the cluster enforces as a warning only; they are left out above.

![Creating the cluster without a CNI and installing Cilium, played at twice the real speed](cilium.gif)

## Undo the changes

Delete the test with `kubectl delete deployment web` and `kubectl delete service web`. Cilium is removed with `helm uninstall cilium -n kube-system`, but the nodes then have no CNI and no kube-proxy, so pods lose their network. To go back to flannel, create the cluster without the patch.

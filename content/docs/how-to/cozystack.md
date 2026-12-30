---
title: Run HeimdallOS clusters in Cozystack or KubeVirt
description: Order a Kubernetes cluster whose nodes are virtual machines that run HeimdallOS, from the Cozystack catalog or with one Helm chart in any Kubernetes cluster that has KubeVirt.
weight: 25
verified: v1.15.0-heimdall.4, 2026-12-30
---
You can have a HeimdallOS cluster without preparing a machine for it. The HeimdallOS catalog application starts virtual machines in your namespace, and they install HeimdallOS on their own disks and form a Kubernetes cluster. You get its kubeconfig in a Secret about two minutes later. In [Cozystack](https://cozystack.io), a platform for building clouds, the application is in the catalog. Any other Kubernetes cluster needs [KubeVirt](https://kubevirt.io), which runs virtual machines as pods, and installs the same application as a Helm chart.

The machines boot installation media made from the signed HeimdallOS release. A small program in your namespace, the provisioner, generates the certificates and keys of the new cluster, gives each machine its configuration, starts etcd once and publishes the credentials. No key is in an image.

![helm installs the chart, kubectl reads the kubeconfig, shows the state of the node through the node API and starts a pod in the new cluster; pauses shortened to two seconds](cluster.gif)

Recording: [cluster.cast](cluster.cast).

The output on this page comes from the end-to-end test of the catalog, [run 52804598327](https://github.com/HeimdallOS/heimdall/actions/runs/52804598327), which orders clusters in [kind](https://kind.sigs.k8s.io) v0.33.0 with KubeVirt v1.9.0. The test installs the chart from a registry on its own machine, `localhost:5000`; the commands below name the published one.

## Before you start

The hosts need x86-64 processors and `/dev/kvm`. Each virtual machine has 2 vCPUs, 4 GiB of memory, of which the host sets aside 2 GiB, and a disk that can grow to 20 GiB. The machines download their system from `ghcr.io` and Kubernetes from `registry.k8s.io`, so they need access to the internet.

The pods of the new cluster use the range `10.42.0.0/16` and its Services `10.43.0.0/16`. Neither may overlap with the ranges of the cluster around it. If they do, set `podSubnet` and `serviceSubnet` in the order.

## In Cozystack

You need Cozystack 1.7.1 or later. An administrator of the platform connects the catalog once, and after that every tenant can order clusters.

### Connect the catalog

`cozypkg`, the package tool of Cozystack, registers the repository. It calls the command `flux`, so [install that](https://fluxcd.io/flux/installation/#install-the-flux-cli) first. Then get `cozypkg`, here for Linux on x86-64:

```bash
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-linux-amd64.tar.gz
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-checksums.txt
sha256sum --check --ignore-missing cozypkg-checksums.txt
tar -xzf cozypkg-linux-amd64.tar.gz cozypkg
sudo install cozypkg /usr/local/bin/
```

Register the repository, and create a `Package` that puts its application into the catalog:

```bash
cozypkg tap oci://ghcr.io/heimdallos/catalog:v0.1.0
kubectl apply -f - <<'END'
apiVersion: cozystack.io/v1alpha1
kind: Package
metadata:
  name: heimdallos.apps
spec:
  variant: default
END
```

`cozypkg add heimdallos.apps` would create the same `Package`, but it can also offer packages of the platform that this catalog does not need, such as `cozystack.keycloak`, and installs them when you press Enter.

The API server of Cozystack restarts to learn the new kind, which takes up to three minutes. Until then an order can fail with `no matches for kind`. Wait for it:

```bash
until kubectl api-resources --api-group=apps.cozystack.io 2>/dev/null | grep heimdallos; do sleep 5; done
kubectl -n cozy-system rollout status deployment/cozystack-api
```

### Order a cluster

In the dashboard, open **Kubernetes Distributions** in the catalog, choose **HeimdallOS**, give the cluster a name and create it. With `kubectl` you need the kubeconfig of the tenant or the role `super-admin` in it. For a tenant called `example`:

```yaml
apiVersion: apps.cozystack.io/v1alpha1
kind: HeimdallOS
metadata:
  name: demo
  namespace: tenant-example
spec:
  controlPlanes: 1
```

Wait for the kubeconfig and save it. A tenant reads credentials as `tenantsecret`, because reading Secrets directly is forbidden to it:

```bash
kubectl -n tenant-example wait tenantsecret/heimdallos-demo-admin-kubeconfig --for=create --timeout=15m
kubectl -n tenant-example get tenantsecret heimdallos-demo-admin-kubeconfig -o jsonpath='{.data.admin\.svc}' | base64 -d >demo.conf
```

Pods in the tenant can use this file as it is. A platform administrator can also reach the cluster from a computer outside, as in [Use the cluster](#use-the-cluster) below, with `heimdallos-demo` in place of `demo` and the namespace of the tenant in place of `clusters`. The roles of a tenant do not include port forwarding, so a tenant that needs access from outside orders the cluster with [an address of its own](#give-the-cluster-an-address).

## In any Kubernetes cluster with KubeVirt

If the cluster does not have KubeVirt yet, its administrator installs it:

```bash
kubectl apply -f https://github.com/kubevirt/kubevirt/releases/download/v1.9.0/kubevirt-operator.yaml
kubectl apply -f https://github.com/kubevirt/kubevirt/releases/download/v1.9.0/kubevirt-cr.yaml
kubectl -n kubevirt wait kubevirt/kubevirt --for=condition=Available --timeout=15m
```

To try this on your own Linux computer, create a cluster with `kind create cluster` first and change one setting in it. A virtual machine takes over the address of its pod and looks for other pods on its own network segment, while kind connects every pod by a link of its own. With this setting the node of kind answers for the pods:

```bash
docker exec kind-control-plane sysctl -w net.ipv4.conf.all.proxy_arp=1
```

Everything else happens in one namespace:

```bash
helm install demo oci://ghcr.io/heimdallos/charts/heimdallos --version 0.1.0 \
  --namespace clusters --create-namespace
kubectl -n clusters wait secret/demo-admin-kubeconfig --for=create --timeout=15m
```

## Use the cluster

Save the kubeconfig and point it at your own computer:

```bash
kubectl -n clusters get secret demo-admin-kubeconfig -o jsonpath='{.data.admin\.svc}' | base64 -d >demo.conf
kubectl --kubeconfig demo.conf config set-cluster demo --server https://127.0.0.1:6443
```

In another terminal, open the connection. The provisioner passes it on to the control plane:

```bash
kubectl -n clusters port-forward deployment/demo-provisioner 6443 50000
```

The nodes are part of the Kubernetes API of a HeimdallOS cluster, so `kubectl` shows what runs on them:

```console
$ kubectl --kubeconfig demo.conf get nodeinfos
NAME     NODE     TYPE           VERSION              STAGE     READY
demo-0   demo-0   controlplane   v1.15.0-heimdall.4   running   true

$ kubectl --kubeconfig demo.conf get nodes -o wide
NAME     STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                          KERNEL-VERSION         CONTAINER-RUNTIME
demo-0   Ready    control-plane   7s    v1.38.0   10.244.0.18   <none>        HeimdallOS (v1.15.0-heimdall.4)   7.3.10-talos (amd64)   containerd://2.3.9
```

The first command can fail for some seconds after the kubeconfig appears, until the node has registered. [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows how to read logs, reboot and upgrade nodes this way.

Control plane machines run your pods too, so a cluster of one machine is complete:

```console
$ kubectl --kubeconfig demo.conf create deployment web --image=registry.k8s.io/e2e-test-images/agnhost:2.53 --replicas=1 -- /agnhost netexec --http-port=8080
deployment.apps/web created

$ kubectl --kubeconfig demo.conf get pods -o wide
NAME                   READY   STATUS    RESTARTS   AGE   IP          NODE     NOMINATED NODE   READINESS GATES
web-79f99574d6-qjhj4   1/1     Running   0          4s    10.42.0.2   demo-0   <none>           <none>
```

`kubectl` also prints a warning here that the pod does not meet the restricted Pod Security standard. The cluster warns about it and starts the pod.

What the node API does not offer through `kubectl` yet, you do with `talosctl` and the second Secret, `demo-node-api`, which holds the client configuration of an administrator of the nodes. Take `talosctl` from the files of the [HeimdallOS release](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.4):

```console
$ kubectl -n clusters get secret demo-node-api -o jsonpath='{.data.talosconfig}' | base64 -d >demo.talosconfig

$ talosctl --talosconfig demo.talosconfig --endpoints 127.0.0.1 get members
NODE          NAMESPACE   TYPE     ID       VERSION   HOSTNAME   MACHINE TYPE   OS                                ADDRESSES
10.244.0.18   cluster     Member   demo-0   1         demo-0     controlplane   HeimdallOS (v1.15.0-heimdall.4)   ["10.244.0.18"]
```

## Choose the size

These are the settings of the order, in Cozystack under `spec` and in Helm as values. All of them have defaults.

| Setting | Default | What it does |
|---|---|---|
| `controlPlanes` | `1` | 1 control plane machine, or 3 for a cluster that survives the loss of one |
| `workers` | `0` | Worker machines, up to 10 |
| `cores`, `memory`, `diskSize` | `2`, `4Gi`, `20Gi` | Size of each machine; at least 2 vCPUs, 3 GiB and 10 GiB |
| `memoryRequest` | `2Gi` | Memory that the host sets aside for each machine; empty means all of it |
| `storageClass` | empty | A persistent disk for a single control plane machine |
| `external`, `host` | `false`, empty | An address outside the cluster around it |
| `podSubnet`, `serviceSubnet` | `10.42.0.0/16`, `10.43.0.0/16` | Address ranges of the new cluster |

Choose the number of control plane machines, the address and the ranges when you order: they go into certificates and configurations that a machine reads only while it installs itself. Workers can be added later. With Helm, repeat the installation as an upgrade, and the new machine joins the cluster:

```bash
helm upgrade demo oci://ghcr.io/heimdallos/charts/heimdallos --version 0.1.0 \
  --namespace clusters --reuse-values --set workers=1
```

If you lower the number again, the machine is deleted and its Node object stays, as `NotReady`. Remove it with `kubectl --kubeconfig demo.conf delete node demo-worker-0`.

### Give the cluster an address

With `external: true` the application creates a Service of type LoadBalancer, `demo-external`, and the machines start once it has an address. The key `admin.conf` of the kubeconfig Secret then holds a kubeconfig with that address. If you reach the cluster by a name, or by an address that the Service does not know, put it into `host`. The Service opens only the Kubernetes API, on port 6443. The node API stays inside.

## What survives when a machine is replaced

A virtual machine gets a new instance when its host fails, when it is evicted or when you restart it from the dashboard. By default the new instance has an empty disk, and what happens next depends on the number of control plane machines. A reboot from inside, for example with a `Reboot` object, is not a replacement and keeps the disk.

With three control plane machines the cluster goes on. In the test we deleted `demo-0`, the machine that had started etcd. The other two answered while it was away. It installed itself again, took its place in etcd without any action from us, and the data was there:

```console
$ kubectl -n clusters delete vmi demo-0
virtualmachineinstance.kubevirt.io "demo-0" deleted from clusters namespace

$ kubectl --kubeconfig demo.conf get etcdmembers
NAME     NODE     ID                 HOSTNAME   LEARNER
demo-0   demo-1   04a5c7da8ee6557a   demo-0     false
demo-1   demo-1   ab25e431cb05fe38   demo-1     false
demo-2   demo-1   f34c6b660d5eb642   demo-2     false
```

![kubectl deletes the virtual machine that started etcd; a minute later it is an etcd member again and the data is still there; pauses shortened to two seconds](replace.gif)

Recording: [replace.cast](replace.cast).

If you replace several machines yourself, wait each time until this list has three members and the column `LEARNER` says `false` for all of them. A learner is still copying the data and has no vote.

With one control plane machine the data is lost with its disk. The provisioner notices that no machine has data any more, says so in its log and starts an empty cluster. The kubeconfig stays valid, because the keys of the cluster are kept in your namespace and not on the machine. To keep the data of a single machine, set `storageClass`: the disk is then a volume that the next instance uses again. In the test the machine came back with another address and with its data. Outside Cozystack this needs KubeVirt's [Containerized Data Importer](https://github.com/kubevirt/containerized-data-importer).

A worker that is replaced joins the cluster again in every case. What its pods wrote to its disk is gone.

A replaced machine installs the HeimdallOS release that the application belongs to. After you [upgrade nodes](/docs/how-to/upgrade-heimdallos/) yourself, remember that a machine replaced later starts from that release again.

## Remove a cluster

In Cozystack, delete the application in the dashboard or with `kubectl -n tenant-example delete heimdalloses.apps.cozystack.io demo`. With Helm:

```bash
helm uninstall demo --namespace clusters
```

This deletes the machines, their disks and all credentials. The test looks for leftovers afterwards and finds none.

An administrator of Cozystack takes the application out of the catalog with `cozypkg del heimdallos.apps` and `cozypkg untap heimdallos.apps`, after the clusters are removed.

## When something does not work

The provisioner writes a line whenever the state of a machine changes. In Cozystack its name is `heimdallos-demo-provisioner`. This is the log of a cluster of one machine that started well, with the text of the errors cut:

```console
$ kubectl -n clusters logs deployment/demo-provisioner
2026-12-30T17:46:36.283Z	INFO	machine changed	{"machine": "demo-0", "state": "not started"}
2026-12-30T17:46:46.808Z	INFO	machine changed	{"machine": "demo-0", "state": "no answer", "error": ...}
2026-12-30T17:47:08.718Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: preparing"}
2026-12-30T17:47:13.712Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: joining"}
2026-12-30T17:47:44.743Z	INFO	machine changed	{"machine": "demo-0", "state": "no answer", "error": ...}
2026-12-30T17:47:48.718Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: joining"}
2026-12-30T17:47:48.727Z	INFO	the machine accepted the request to bootstrap etcd	{"machine": "demo-0"}
2026-12-30T17:48:03.708Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: member"}
2026-12-30T17:48:18.730Z	INFO	the Kubernetes API is ready, its kubeconfig is published
```

**A machine stays at `not started`.** Look at it with `kubectl -n clusters get vmi,pods` and `kubectl -n clusters get events --sort-by=.lastTimestamp`. `Insufficient devices.kubevirt.io/kvm` means that no host offers `/dev/kvm`, `Insufficient memory` that none has room, and `exceeded quota` that the quota of the namespace is too small.

**A machine stays at `no answer`.** This is normal while it boots and while it restarts from its own disk. If it lasts longer than ten minutes, read the console of the machine:

```bash
kubectl -n clusters logs -l kubevirt.io=virt-launcher -c guest-console-log --tail=100
```

If the console shows that the system runs, the network does not carry traffic from pods to the machine. On kind, the setting [above](#in-any-kubernetes-cluster-with-kubevirt) repairs that.

**The log says `waiting for the load balancer address`.** Nothing in the cluster gives addresses to Services of type LoadBalancer. Order the cluster without `external`, or with a `host` that you route to it yourself.

**`kubectl port-forward` says that it can't listen on port 6443.** Another program on your computer uses the port. Take another one in both places, for example `16443:6443` and `https://127.0.0.1:16443`.

**The cluster is empty after a restart.** It had one control plane machine without a `storageClass`; [What survives when a machine is replaced](#what-survives-when-a-machine-is-replaced) explains both ways to avoid that.

If this does not help, [open an issue](https://github.com/HeimdallOS/heimdall/issues) with the log of the provisioner and the last lines of the console.

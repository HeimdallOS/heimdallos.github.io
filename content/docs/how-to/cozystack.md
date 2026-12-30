---
title: Run HeimdallOS clusters in Cozystack or KubeVirt
description: Order a Kubernetes cluster whose nodes are virtual machines that run HeimdallOS, from the Cozystack catalog or with one Helm chart in any Kubernetes cluster that has KubeVirt.
weight: 25
verified: v1.15.0-heimdall.5, 2026-12-30
---
You can have a HeimdallOS cluster without preparing a machine for it. The HeimdallOS catalog application starts virtual machines in your namespace, and they install HeimdallOS on their own disks and form a Kubernetes cluster. You get its kubeconfig in a Secret about two minutes later. In [Cozystack](https://cozystack.io), a platform for building clouds, the application is in the catalog. Any other Kubernetes cluster needs [KubeVirt](https://kubevirt.io), which runs virtual machines as pods, and installs the same application as a Helm chart.

The machines boot installation media made from the signed HeimdallOS release. A small program in your namespace, the provisioner, generates the certificates and keys of the new cluster, gives each machine its configuration, starts etcd once and publishes the credentials. No key is in an image.

![helm installs the chart, kubectl reads the kubeconfig, shows the state of the node through the node API and starts a pod in the new cluster; pauses shortened to two seconds](cluster.gif)

Recording: [cluster.cast](cluster.cast).

The output on this page comes from the end-to-end test of the catalog, [run 52845756810](https://github.com/HeimdallOS/heimdall/actions/runs/52845756810), which orders clusters in [kind](https://kind.sigs.k8s.io) v0.33.0 with KubeVirt v1.9.0. The test installs the chart from a registry on its own machine, `localhost:5000`; the commands below name the published one. The output in the section about Cozystack comes from a live installation, where a tenant ordered a cluster from the published catalog.

## Before you start

The hosts need x86-64 processors and `/dev/kvm`. Each virtual machine has 2 vCPUs, 4 GiB of memory, of which the host sets aside 2 GiB, and a disk of 20 GiB. The disk is a file on the host unless you choose a storage class, and the host sets aside 21 GiB for it. The machines download their system from `ghcr.io` and Kubernetes from `registry.k8s.io`, so they need access to the internet.

The pods of the new cluster use the range `10.42.0.0/16` and its Services `10.43.0.0/16`. Neither may overlap with the ranges of the cluster around it. If they do, set `podSubnet` and `serviceSubnet` in the order. The provisioner refuses ranges that overlap with each other or contain the address of its own Service, and names them in its log.

## Decide first how you will reach the cluster

The address of a cluster is part of its certificate, and a machine reads it only while it installs itself. If you want to reach the cluster from outside, order it that way from the beginning.

With `external: true` the application creates a Service of type LoadBalancer, the machines start once it has an address, and the key `admin.conf` of the kubeconfig Secret holds a kubeconfig with that address. If you use a name, or an address that the Service does not know, put it into `host`. The Service opens only the Kubernetes API, on port 6443. The node API stays inside.

Without `external` the cluster is reachable from pods around it, and through a connection that you open from your computer. An administrator of the surrounding cluster opens it with `kubectl port-forward`. The roles of a Cozystack tenant do not allow that command, so a tenant orders with `external: true`, or uses `virtctl`, as shown below.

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

Register the repository. This installs nothing yet; the `Package` after it puts the application into the catalog:

```console
$ cozypkg tap oci://ghcr.io/heimdallos/catalog:v0.1.1 \
    --certificate-identity https://github.com/HeimdallOS/heimdall/.github/workflows/heimdall-catalog-publish.yaml@refs/heads/main \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com
Tapped oci://ghcr.io/heimdallos/catalog@sha256:eb1246888628cdde085e566c2303e7cca0479f3fb0494c6ae28e08f95be5674c
  OCIRepository/tap-heimdallos-catalog
  PackageSource/heimdallos.apps
Tapping installs nothing. Install an app with:
  cozypkg add heimdallos.apps
A privileged install component is not installed until you confirm it with 'cozypkg add --allow-privileged'.
```

With the two `--certificate` options the platform checks that the catalog was signed by the publishing workflow of HeimdallOS. Create the `Package`:

```bash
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

The package is ready when its status says so:

```console
$ kubectl get package heimdallos.apps
NAME              VARIANT   READY   STATUS
heimdallos.apps   default   True    reconciliation succeeded, generated 1 helmrelease(s)
```

### Order a cluster

In the dashboard, open **Kubernetes Distributions** in the catalog, choose **HeimdallOS**, give the cluster a name and create it. With `kubectl` you need the kubeconfig of the tenant or the role `super-admin` in it. This order is for a tenant called `example`:

```yaml
apiVersion: apps.cozystack.io/v1alpha1
kind: HeimdallOS
metadata:
  name: demo
  namespace: tenant-example
spec:
  controlPlanes: 1
  workers: 0
  cores: 2
  memory: 4Gi
  diskSize: 20Gi
```

To give its Kubernetes API an address outside the platform, add `external: true`. This works only if the platform has a free address for the Service. The live test above had none, so there we tried the order without `external`.

Wait for the kubeconfig. In the live test it was there about two minutes after the order. Cozystack shows a tenant only the Secrets that are meant for it, as the resource `tenantsecret`; the Secret with the keys of the certificate authorities is not among them. The first command waits until the Secret exists, the second until the cluster is ready:

```console
$ kubectl -n tenant-example wait tenantsecret/heimdallos-demo-admin-kubeconfig --for=create --timeout=2m
tenantsecret.core.cozystack.io/heimdallos-demo-admin-kubeconfig condition met

$ kubectl -n tenant-example wait tenantsecret/heimdallos-demo-admin-kubeconfig --for=jsonpath='{.data.admin\.svc}' --timeout=15m
tenantsecret.core.cozystack.io/heimdallos-demo-admin-kubeconfig condition met
```

The Secret has a kubeconfig for each way to the cluster. `admin.svc` names the Service `heimdallos-demo` and is for pods in the tenant. An order with `external: true` also gets `admin.conf`, which has the outside address and works from your computer without further steps:

```bash
kubectl -n tenant-example get tenantsecret heimdallos-demo-admin-kubeconfig -o jsonpath='{.data.admin\.conf}' | base64 -d >demo.conf
```

Without `external`, open a connection to the control plane machine with [`virtctl`](https://kubevirt.io/user-guide/user_workloads/virtctl_client_tool/), the command-line tool of KubeVirt. Save `admin.svc`, point it at your computer, and start `virtctl`:

```bash
kubectl -n tenant-example get tenantsecret heimdallos-demo-admin-kubeconfig -o jsonpath='{.data.admin\.svc}' | base64 -d >demo.conf
kubectl --kubeconfig demo.conf config set-cluster heimdallos-demo --server https://127.0.0.1:6443
virtctl -n tenant-example port-forward vmi/heimdallos-demo-0 6443
```

In another terminal, use the cluster. The lists stay empty for some seconds, until the node has registered:

```console
$ kubectl --kubeconfig demo.conf get nodeinfos
NAME                NODE                TYPE           VERSION              STAGE     READY
heimdallos-demo-0   heimdallos-demo-0   controlplane   v1.15.0-heimdall.5   running   true

$ kubectl --kubeconfig demo.conf get nodes
NAME                STATUS   ROLES           AGE   VERSION
heimdallos-demo-0   Ready    control-plane   11s   v1.38.0
```

A platform administrator can also follow [Use the cluster](#use-the-cluster) below, with `heimdallos-demo` in place of `demo` in the names of objects and the namespace of the tenant in place of `clusters`.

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
helm install demo oci://ghcr.io/heimdallos/charts/heimdallos --version 0.1.1 \
  --namespace clusters --create-namespace
kubectl -n clusters wait secret/demo-admin-kubeconfig --for=jsonpath='{.data.admin\.svc}' --timeout=15m
```

To give the cluster an address outside, add `--set external=true`, and use the key `admin.conf` of the Secret without the steps for a forwarded port below.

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

The connection leads to one machine and ends when that machine is replaced. Start the command again then.

The nodes are part of the Kubernetes API of a HeimdallOS cluster, so `kubectl` shows what runs on them:

```console
$ kubectl --kubeconfig demo.conf get nodeinfos
NAME     NODE     TYPE           VERSION              STAGE     READY
demo-0   demo-0   controlplane   v1.15.0-heimdall.5   running   true

$ kubectl --kubeconfig demo.conf get nodes -o wide
NAME     STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                          KERNEL-VERSION         CONTAINER-RUNTIME
demo-0   Ready    control-plane   6s    v1.38.0   10.244.0.18   <none>        HeimdallOS (v1.15.0-heimdall.5)   7.3.10-talos (amd64)   containerd://2.3.9
```

The first command can fail for some seconds after the kubeconfig appears, until the node has registered. [Manage nodes with kubectl](/docs/how-to/manage-nodes-with-kubectl/) shows how to read logs, reboot and upgrade nodes this way.

Control plane machines run your pods too, so a cluster of one machine is complete:

```console
$ kubectl --kubeconfig demo.conf create deployment web --image=registry.k8s.io/e2e-test-images/agnhost:2.53 --replicas=1 -- /agnhost netexec --http-port=8080
deployment.apps/web created

$ kubectl --kubeconfig demo.conf get pods -o wide
NAME                   READY   STATUS    RESTARTS   AGE   IP          NODE     NOMINATED NODE   READINESS GATES
web-79f99574d6-z98ch   1/1     Running   0          3s    10.42.0.2   demo-0   <none>           <none>
```

`kubectl` also prints a warning here that the pod does not meet the restricted Pod Security standard. The cluster warns about it and starts the pod.

What the node API does not offer through `kubectl` yet, you do with `talosctl` and the second Secret, `demo-node-api`, which holds the client configuration of an administrator of the nodes. Take `talosctl` from the files of the [HeimdallOS release](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.5):

```console
$ kubectl -n clusters get secret demo-node-api -o jsonpath='{.data.talosconfig}' | base64 -d >demo.talosconfig

$ talosctl --talosconfig demo.talosconfig --endpoints 127.0.0.1 get members
NODE          NAMESPACE   TYPE     ID       VERSION   HOSTNAME   MACHINE TYPE   OS                                ADDRESSES
10.244.0.18   cluster     Member   demo-0   2         demo-0     controlplane   HeimdallOS (v1.15.0-heimdall.5)   ["10.244.0.18"]
```

## Choose the size

These are the settings of the order, in Cozystack under `spec` and in Helm as values. All of them have defaults.

| Setting | Default | What it does |
|---|---|---|
| `controlPlanes` | `1` | 1 control plane machine, or 3 for a cluster that survives the loss of one |
| `workers` | `0` | Worker machines, up to 10 |
| `cores`, `memory`, `diskSize` | `2`, `4Gi`, `20Gi` | Size of each machine: 2 to 64 vCPUs, `3Gi` to `999Gi` of memory and `10Gi` to `999Gi` of disk |
| `memoryRequest` | `2Gi` | Memory that the host sets aside for each machine; empty means all of it |
| `storageClass` | empty | A persistent disk for a single control plane machine |
| `external`, `host` | `false`, empty | An address outside the cluster around it |
| `podSubnet`, `serviceSubnet` | `10.42.0.0/16`, `10.43.0.0/16` | Address ranges of the new cluster |

Choose the number of control plane machines, the address and the ranges when you order: they go into certificates and configurations that a machine reads only while it installs itself. If the address changes later, the provisioner writes the new one into the kubeconfig and warns in its log that the certificates of the machines do not have it.

An upgrade that lowers `controlPlanes` is refused, because etcd would still count the missing machines, and so is one that changes `storageClass`, because the machine would start with another disk. Nothing in the cluster changes then.

A change of `cores`, `memory` or `diskSize` does not restart a machine. Its next instance gets the new size. You can [replace](#what-survives-when-a-machine-is-replaced) workers, and the machines of a control plane of three, one by one. A single control plane machine without a `storageClass` loses its data when you replace it. A persistent disk keeps the size it was made with.

Workers can be added later. With Helm, repeat the installation as an upgrade, and the new machine joins the cluster:

```bash
helm upgrade demo oci://ghcr.io/heimdallos/charts/heimdallos --version 0.1.1 \
  --namespace clusters --reuse-values --set workers=1
```

If you lower the number again, the machine is deleted and its Node object stays, as `NotReady`. Remove it with `kubectl --kubeconfig demo.conf delete node demo-worker-0`.

## What survives when a machine is replaced

A virtual machine gets a new instance when its host fails, when it is evicted or when you restart it from the dashboard. By default the new instance has an empty disk, and what happens next depends on the number of control plane machines. A reboot from inside, for example with a `Reboot` object, is not a replacement and keeps the disk.

With three control plane machines the cluster goes on. In the test we deleted `demo-0`, the machine that had started etcd. The other two answered while it was away. It installed itself again, took its place in etcd without any action from us, and the data was there:

```console
$ kubectl -n clusters delete vmi demo-0
virtualmachineinstance.kubevirt.io "demo-0" deleted from clusters namespace

$ kubectl --kubeconfig demo.conf get etcdmembers
NAME     NODE     ID                 HOSTNAME   LEARNER
demo-0   demo-1   796e0783eeed14fd   demo-0     false
demo-1   demo-1   ab4fbdc944df9b37   demo-1     false
demo-2   demo-1   ce7a7c2ca254b1c3   demo-2     false
```

![kubectl deletes the virtual machine that started etcd; a minute later it is an etcd member again and the data is still there; pauses shortened to two seconds](replace.gif)

Recording: [replace.cast](replace.cast).

If you replace several machines yourself, wait each time until this list has three members and the column `LEARNER` says `false` for all of them. A learner is still copying the data and has no vote. When an administrator drains hosts, a PodDisruptionBudget does this waiting: as long as one of the three machines is missing or a learner, Kubernetes refuses to evict another.

If two of the three lose their disks at the same time, the third still has the data, but etcd needs two members to agree on anything. The Kubernetes API does not answer any more, and the cluster does not come back by itself. The provisioner says so in its log and does not start an empty cluster over the remaining data:

```console
$ kubectl -n clusters logs deployment/demo-provisioner | tail -n 1
2026-12-30T21:58:06.518Z	WARN	2 of 3 control plane machines lost their data (demo-0, demo-1): etcd has no quorum, and the cluster does not come back by itself
```

The node API of the machines still answers, so you can look at what is left. Name the machine that kept its disk by its address, which `kubectl -n clusters get vmi` shows, because `talosctl` otherwise asks the addresses of the lost ones too:

```console
$ talosctl --talosconfig demo.talosconfig --endpoints 127.0.0.1 --nodes 10.244.0.20 service etcd
NODE                  10.244.0.20
ID                    etcd
STATE                 Running
HEALTH                Fail
LAST HEALTH MESSAGE   context deadline exceeded
```

Order a new cluster and restore your data into it from a backup.

After a replacement, start `kubectl port-forward` again, and save the file from `demo-node-api` again, because it lists the machines by their addresses and a new instance has another one. The kubeconfig does not change. The provisioner replaces the certificates in both Secrets two months before they end, which is ten months after it issued them; read both again then.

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

First find out how far the order got. What you can look at depends on your rights: a Cozystack tenant sees the order, the pods, the events and the console of its machines, and does not see logs of pods. Whoever administers the surrounding cluster sees everything.

### What a tenant can look at

The object that you created says whether the platform accepted the order. The pods and the events say whether the machines found a host:

```bash
kubectl -n tenant-example describe heimdalloses.apps.cozystack.io demo
kubectl -n tenant-example get pods
kubectl -n tenant-example get events --sort-by=.lastTimestamp
```

**No pod with `virt-launcher` in its name appears.** The status of the object has the reason, for example a value that the application refuses, as in `'5Gi' does not match pattern`. If the status is fine, look for `FailedCreate` in the events: `exceeded quota` means that the quota of the tenant is too small.

**The pod of a machine stays `Pending`.** Its events have the reason. `Insufficient devices.kubevirt.io/kvm` means that no host offers `/dev/kvm`, `Insufficient memory` or `Insufficient ephemeral-storage` that none has room.

**The pod stays at `Init:0/2`,** and an event says `secret "heimdallos-demo-0-config" not found`. The machine waits for its configuration. With `external: true` this means that the Service has no address yet: `kubectl -n tenant-example get service heimdallos-demo-external` shows `<pending>`. Your platform gives no addresses to load balancers then; order again without `external`, or ask its administrator. Otherwise the provisioner did not get to work, and its log is for the administrator.

**The pod runs, and the kubeconfig does not appear within fifteen minutes.** Watch the console of the machine, in the dashboard or with `virtctl`. It shows what the machine writes from now on:

```bash
virtctl -n tenant-example console heimdallos-demo-0
```

### What an administrator can look at

The provisioner writes a line whenever the state of a control plane machine changes. It does not watch workers. In Cozystack its name is `heimdallos-demo-provisioner`. This is the whole log of a cluster of one machine that started well:

```console
$ kubectl -n clusters logs deployment/demo-provisioner
2026-12-30T21:48:05.321Z	INFO	machine changed	{"machine": "demo-0", "state": "not started"}
2026-12-30T21:48:05.328Z	INFO	still starting: waiting for a control plane machine to become an etcd member
2026-12-30T21:48:09.225Z	INFO	machine changed	{"machine": "demo-0", "state": "does not answer yet", "reason": "connection refused"}
2026-12-30T21:48:39.699Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: joining"}
2026-12-30T21:48:40.712Z	INFO	still starting: bootstrapping etcd on demo-0: waiting until it can bootstrap etcd: bootstrap is not available yet
2026-12-30T21:49:14.524Z	INFO	machine changed	{"machine": "demo-0", "state": "does not answer yet", "reason": "connection refused"}
2026-12-30T21:49:14.527Z	INFO	still starting: waiting for a control plane machine to become an etcd member
2026-12-30T21:49:19.235Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: joining"}
2026-12-30T21:49:19.243Z	INFO	the machine accepted the request to bootstrap etcd	{"machine": "demo-0"}
2026-12-30T21:49:34.235Z	INFO	machine changed	{"machine": "demo-0", "state": "etcd: member"}
2026-12-30T21:49:34.238Z	INFO	still starting: getting a kubeconfig from demo-0: waiting for the Kubernetes API: connection refused
2026-12-30T21:49:44.272Z	INFO	the Kubernetes API is ready, its kubeconfig is published	{"secret": "demo-admin-kubeconfig"}
```

**The state stays at `not started`.** The machine has no running pod. Look at the pods and the events as [above](#what-a-tenant-can-look-at).

**The state stays at `does not answer yet`.** This is normal while a machine boots and while it restarts from its own disk. If it lasts longer than ten minutes, read what the console of this machine has shown since it started:

```bash
kubectl -n clusters logs -l catalog.heimdallos.dev/machine=demo-0 -c guest-console-log --tail=100
```

If the console shows that the system runs, the network does not carry traffic from pods to the machine. On kind, the setting [above](#in-any-kubernetes-cluster-with-kubevirt) repairs that.

**The log says `waiting for the load balancer address`.** Nothing in the cluster gives addresses to Services of type LoadBalancer. Order the cluster without `external`, or with a `host` that you route to it yourself.

**`kubectl port-forward` says that it can't listen on port 6443.** Another program on your computer uses the port. Take another one in both places, for example `16443:6443` and `https://127.0.0.1:16443`.

**The cluster is empty after a restart.** It had one control plane machine without a `storageClass`; [What survives when a machine is replaced](#what-survives-when-a-machine-is-replaced) explains both ways to avoid that.

If this does not help, [open an issue](https://github.com/HeimdallOS/heimdall/issues) with the log of the provisioner, if you can read it, and the last lines of the console.

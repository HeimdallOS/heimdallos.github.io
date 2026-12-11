---
title: Rotate certificates and the cluster CA
description: Issue a new talosconfig, give someone read-only access, and replace the certificate authorities of the HeimdallOS API and the Kubernetes API without downtime.
weight: 140
---
A HeimdallOS cluster has two certificate authorities that you work with directly. The HeimdallOS API CA signs the certificates of `apid` on every node and the client certificate in your `talosconfig`. The Kubernetes CA signs the certificates of the Kubernetes components and the client certificate in your kubeconfig. This page shows how to issue a new client certificate, which you do when the old one is about to expire or when you give access to another person, and how to replace both CAs, which you do when a CA key or an admin `talosconfig` may have leaked.

You do not need to rotate the certificates of the nodes themselves. Each node issues its own server certificates from the CA and issues them again when half of their lifetime has passed. The client certificates are different: a `talosconfig` and a kubeconfig stay valid until they expire, one year after they were issued, and a node cannot revoke them. The only way to make a leaked client certificate useless before then is to replace the CA that signed it.

The commands below were recorded on 11 December 2026 on a cluster of three control plane nodes (10.5.0.2 to 10.5.0.4) and one worker (10.5.0.5), running HeimdallOS v1.15.0-dev.8 and Kubernetes v1.37.4. A small web service ran during the rotation, and a script on the host asked it for a page once a second.

## Before you start

You need `talosctl` with a `talosconfig` that has the `os:admin` role, and `kubectl`. Check when your current client certificate expires:

```console
$ talosctl config info
Current context:     ops
Nodes:               not defined
Endpoints:           10.5.0.2, 10.5.0.3, 10.5.0.4
Roles:               os:admin
Certificate expires: 1 year from now (2027-12-11)
```

## Issue a new talosconfig

`talosctl config new` asks a control plane node to sign a new client certificate and writes a `talosconfig` with it. Choose the role with `--roles` and the lifetime with `--crt-ttl`. Here we issue an admin configuration valid for 30 days:

```console
$ talosctl -n 10.5.0.2 config new --roles os:admin --crt-ttl 720h admin.talosconfig
$ talosctl --talosconfig admin.talosconfig config info
Current context:     admin@ops
Nodes:               not defined
Endpoints:           10.5.0.2, 10.5.0.3, 10.5.0.4
Roles:               os:admin
Certificate expires: 4 weeks from now (2027-01-10)
$ talosctl --talosconfig admin.talosconfig -n 10.5.0.2 version --short
Client:
HeimdallOS v1.15.0-dev.8
Server:
	NODE:        10.5.0.2
	Tag:         v1.15.0-dev.8
	SHA:         11b437f8
	...
	Enabled:     RBAC
```

To give a colleague access that can read the state of the cluster but change nothing, issue a configuration with the `os:reader` role. The node refuses any call that changes something:

```console
$ talosctl -n 10.5.0.2 config new --roles os:reader reader.talosconfig
$ talosctl --talosconfig reader.talosconfig -n 10.5.0.5 reboot --wait=false
error executing reboot on node 10.5.0.5: rpc error: code = PermissionDenied desc = not authorized
```

Between the two sits `os:operator`, which can also reboot nodes and make other management calls that do not expose secrets. The `os:etcd:backup` role can only take etcd snapshots, which suits a backup job.

A new `talosconfig` does not invalidate the old one. If you issued a new configuration because the old one was lost or stolen, replace the CA as described in the next section.

## Replace the CAs

`talosctl rotate-ca` replaces the HeimdallOS API CA and the Kubernetes CA in steps that keep the cluster available. It first adds the new CA to the list of accepted CAs on every node, then makes it the CA that issues certificates while the old CA is still accepted, checks that it can connect with certificates of the new CA, and only then removes the old CA. Pass the addresses of all nodes, because the command changes the machine configuration of each of them.

The command runs in dry-run mode by default: it shows the plan and checks that it can reach every node, but it changes nothing.

```console
$ talosctl -n 10.5.0.2 rotate-ca --control-plane-nodes 10.5.0.2,10.5.0.3,10.5.0.4 --worker-nodes 10.5.0.5
> Starting Talos API PKI rotation, dry-run mode true...
> Using config context: "ops"
> Using Talos API endpoints: ["10.5.0.2" "10.5.0.3" "10.5.0.4"]
> Cluster topology:
  - control plane nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.4"]
  - worker nodes: ["10.5.0.5"]
> Current Talos CA:
  ...
> Verifying connectivity with existing PKI:
  - 10.5.0.2: OK (dry-run)
  - 10.5.0.3: OK (dry-run)
  - 10.5.0.4: OK (dry-run)
  - 10.5.0.5: OK (dry-run)
> Adding new Talos CA as accepted...
  - 10.5.0.2: skipped (dry-run)
  ...
> Dry-run mode enabled, no changes were made to the cluster, re-run with `--dry-run=false` to apply the changes.
> Starting Kubernetes API PKI rotation, dry-run mode true...
  ...
> Dry-run mode enabled, no changes were made to the cluster, re-run with `--dry-run=false` to apply the changes.
```

The command prints the certificates and the private keys of the current and the new CA, and the dry run does too ([HeimdallOS/heimdall#61](https://github.com/HeimdallOS/heimdall/issues/61)). We removed the keys from the output on this page and from the recording. Until the issue is fixed, run `rotate-ca` in a terminal that nobody records and whose output does not go to a CI log.

Keep copies of the old client configurations before you start, so that you can check afterwards that they no longer work. Then run the rotation with `--dry-run=false`. The `--output` flag names the file for the new `talosconfig`; the default is `talosconfig` in the current directory.

```console
$ cp ~/.talos/config old.talosconfig
$ cp ~/.kube/config old.kubeconfig
$ talosctl -n 10.5.0.2 rotate-ca --control-plane-nodes 10.5.0.2,10.5.0.3,10.5.0.4 --worker-nodes 10.5.0.5 --dry-run=false --output new.talosconfig
> Starting Talos API PKI rotation, dry-run mode false...
...
> Verifying connectivity with existing PKI:
  - 10.5.0.2: OK (version v1.15.0-dev.8)
  ...
> Adding new Talos CA as accepted...
  - 10.5.0.2: OK
  ...
> Verifying connectivity with new client cert, but old server CA:
  - 10.5.0.2: OK (version v1.15.0-dev.8)
  ...
> Making new Talos CA the issuing CA, old Talos CA the accepted CA...
  - 10.5.0.2: OK
  ...
> Removing old Talos CA from the accepted CAs...
  - 10.5.0.2: OK
  ...
> Writing new talosconfig to "new.talosconfig"
> Starting Kubernetes API PKI rotation, dry-run mode false...
...
> Making new Kubernetes CA the issuing CA, old Kubernetes CA the accepted CA...
  ...
> Waiting for control plane static pods to be updated...
[2026-12-11 13:18:29] [INFO] retrying error: 10.5.0.2: kube-apiserver: waiting, secrets version mismatch: got "2", expected "3"
[2026-12-11 13:18:30] [INFO] retrying error: 10.5.0.2: kube-apiserver: pod is not found
[2026-12-11 13:18:31] [INFO] retrying error: 10.5.0.2: kube-apiserver: pod is not ready
  - 10.5.0.2: kube-apiserver OK
  - 10.5.0.2: kube-controller-manager OK
  ...
> Removing old Kubernetes CA from the accepted CAs...
  ...
> Verifying connectivity with new PKI...
[2026-12-11 13:18:53] [INFO] retrying error: nodes not ready: ["ops-controlplane-1" "ops-controlplane-2" "ops-controlplane-3"]
[2026-12-11 13:18:54] [INFO] retrying error: nodes not ready: ["ops-controlplane-1" "ops-controlplane-2"]
 - OK (4 nodes ready)
...
> Kubernetes CA rotation done, new 'kubeconfig' can be fetched with `talosctl kubeconfig`.
```

The `retrying error` lines are expected. The Kubernetes control plane pods restart with certificates of the new CA, and the nodes report `NotReady` for a few seconds while the kubelets reconnect. The whole rotation took about a minute.

![Issuing a new talosconfig and rotating both CAs, pauses shortened to three seconds](rotate.gif)

Recording, with the keys removed: [rotate.cast](rotate.cast).

## Check the result

The new `talosconfig` works on every node:

```console
$ talosctl --talosconfig new.talosconfig -n 10.5.0.2,10.5.0.5 version --short
Client:
HeimdallOS v1.15.0-dev.8
Server:
	NODE:        10.5.0.5
	Tag:         v1.15.0-dev.8
	...
	NODE:        10.5.0.2
	Tag:         v1.15.0-dev.8
	...
```

The old configurations no longer work. This includes `admin.talosconfig`, which we issued earlier on this page, because the old CA signed it:

```console
$ timeout 20 talosctl --talosconfig old.talosconfig -n 10.5.0.2 version --short
Client:
HeimdallOS v1.15.0-dev.8
Server:
error getting version from node 10.5.0.2: rpc error: code = Unavailable desc = connection error: desc = "transport: authentication handshake failed: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
$ timeout 20 talosctl --talosconfig admin.talosconfig -n 10.5.0.2 version --short
...
error getting version from node 10.5.0.2: rpc error: code = Unavailable desc = connection error: desc = "transport: authentication handshake failed: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
$ kubectl --kubeconfig old.kubeconfig get nodes --request-timeout=10s
Unable to connect to the server: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
```

Make the new `talosconfig` your default, fetch a new kubeconfig, and run the health check:

```console
$ cp new.talosconfig ~/.talos/config
$ talosctl -n 10.5.0.2 kubeconfig --force
$ kubectl get nodes
NAME                 STATUS   ROLES           AGE   VERSION
ops-controlplane-1   Ready    control-plane   32m   v1.37.4
ops-controlplane-2   Ready    control-plane   32m   v1.37.4
ops-controlplane-3   Ready    control-plane   32m   v1.37.4
ops-worker-1         Ready    <none>          32m   v1.37.4
$ talosctl -n 10.5.0.2 health --wait-timeout 5m
discovered nodes: ["10.5.0.2" "10.5.0.3" "10.5.0.4" "10.5.0.5"]
waiting for etcd to be healthy: ...
waiting for etcd to be healthy: OK
...
waiting for all k8s nodes to report schedulable: OK
$ ~/day2/probe-summary.sh
attempts: 51, answered: 51, failed: 0
```

The web service answered every request during the rotation. Pods keep running through it, because the kubelets and the service account tokens keep working; only clients outside the cluster that use an old kubeconfig or `talosconfig` lose access. Hand out new configurations to everyone who needs them, issued with `talosctl config new` from the new `talosconfig`.

`rotate-ca` rotates the HeimdallOS API and Kubernetes CAs by default. The etcd CA is rotated only with `--etcd`, and only on clusters whose machine configuration keeps the etcd CA in a separate `EtcdCAConfig` document.

## Undo

You cannot undo a CA rotation: the old CA is removed from the nodes at the end, and the command does not keep it. If the command stops in the middle, find out which of the two configurations still connects to all nodes and run the command again with it. We did not interrupt a rotation in our run.

## Troubleshooting

`rotate-ca` stops at `Verifying connectivity with existing PKI`
: One of the nodes you listed does not answer, or you left a node out. The command must reach every node, because a node it skips keeps only the old CA and loses contact with the rest of the cluster. Bring the node back or remove it from the cluster before you rotate.

`x509: certificate signed by unknown authority` after the rotation
: The client still uses a configuration from before the rotation. Use the `talosconfig` written by `--output`, and fetch the kubeconfig again with `talosctl kubeconfig --force`.

`PermissionDenied desc = not authorized`
: The `talosconfig` has a role that does not allow the call, as with the `os:reader` configuration above. Check the role with `talosctl config info`.

---
title: Rotate certificates and the cluster CA
description: Issue a new talosconfig, give someone read-only access, and replace the certificate authorities of the HeimdallOS API and the Kubernetes API without downtime.
weight: 140
verified: v1.15.0-e2e.315, 2026-12-31
---
A HeimdallOS cluster has two certificate authorities that you work with directly. The HeimdallOS API CA signs the certificates of `apid` on every node and the client certificate in your `talosconfig`. The Kubernetes CA signs the certificates of the Kubernetes components and the client certificate in your kubeconfig. This page shows how to issue a new client certificate, which you do when the old one is about to expire or when you give access to another person, and how to replace both CAs, which you do when a CA key or an admin `talosconfig` may have leaked.

You do not need to rotate the certificates of the nodes themselves. Each node issues its own server certificates from the CA and issues them again when half of their lifetime has passed. The client certificates are different: a `talosconfig` and a kubeconfig stay valid until they expire, one year after they were issued, and a node cannot revoke them. The only way to make a leaked client certificate useless before then is to replace the CA that signed it.

The commands below were recorded on 31 December 2026 on a cluster of three control plane nodes (172.20.1.2 to 172.20.1.4) and one worker (172.20.1.5) in QEMU, running a test build of HeimdallOS and Kubernetes v1.38.0. A small web service ran during the rotation, and a script on the host asked it for a page once a second. The options `--wait-before-switch` and `--remove-other-cas` ship in the first release after [HeimdallOS/heimdall#226](https://github.com/HeimdallOS/heimdall/pull/226) and [HeimdallOS/heimdall#239](https://github.com/HeimdallOS/heimdall/pull/239).

## Before you start

You need `talosctl` with a `talosconfig` that has the `os:admin` role, and `kubectl`. Check when your current client certificate expires:

```console
$ talosctl config info
Current context:     e2e-qemu
Nodes:               172.20.1.2
Endpoints:           172.20.1.2, 172.20.1.3, 172.20.1.4
Roles:               os:admin
Certificate expires: 1 year from now (2027-12-31)
```

## Issue a new talosconfig

`talosctl config new` asks a control plane node to sign a new client certificate and writes a `talosconfig` with it. Choose the role with `--roles` and the lifetime with `--crt-ttl`. Here we issue an admin configuration valid for 30 days:

```console
$ talosctl -n 172.20.1.2 config new --roles os:admin --crt-ttl 720h admin.talosconfig
$ talosctl --talosconfig admin.talosconfig config info
Current context:     admin@e2e-qemu
Nodes:               not defined
Endpoints:           172.20.1.2, 172.20.1.3, 172.20.1.4
Roles:               os:admin
Certificate expires: 4 weeks from now (2027-01-30)
$ talosctl --talosconfig admin.talosconfig -n 172.20.1.2 version --short
Client:
HeimdallOS v1.15.0-e2e.315
Server:
	NODE:        172.20.1.2
	Tag:         v1.15.0-e2e.315
	SHA:         d76f2f23
	...
	Enabled:     RBAC
```

To give a colleague access that can read the state of the cluster but change nothing, issue a configuration with the `os:reader` role. The node refuses any call that changes something:

```console
$ talosctl -n 172.20.1.2 config new --roles os:reader reader.talosconfig
$ talosctl --talosconfig reader.talosconfig -n 172.20.1.5 reboot --wait=false
error executing reboot on node 172.20.1.5: rpc error: code = PermissionDenied desc = not authorized
```

Between the two sits `os:operator`, which can also reboot nodes and make other management calls that do not expose secrets. The `os:etcd:backup` role can only take etcd snapshots, which suits a backup job.

A new `talosconfig` does not invalidate the old one. If you issued a new configuration because the old one was lost or stolen, replace the CA as described in the next section.

## Replace the CAs

`talosctl rotate-ca` replaces the HeimdallOS API CA and the Kubernetes CA one after the other, in steps that keep the cluster available. For each of them it does the following:

1. It adds the new CA to the accepted CAs of every node. The nodes still use certificates of the old CA.
2. It makes the new CA the one that issues certificates. The nodes still accept the old CA.
3. It checks that it can connect with certificates of the new CA, and removes the old CA.

Pass the addresses of all nodes, because the command changes the machine configuration of each of them. By default the command is a dry run: it shows the plan and checks that it can reach every node, but it changes nothing.

```console
$ talosctl -n 172.20.1.2 rotate-ca --control-plane-nodes 172.20.1.2,172.20.1.3,172.20.1.4 --worker-nodes 172.20.1.5
> Starting HeimdallOS API PKI rotation, dry-run mode true...
> Using config context: "e2e-qemu"
> Using HeimdallOS API endpoints: ["172.20.1.2" "172.20.1.3" "172.20.1.4"]
> Cluster topology:
  - control plane nodes: ["172.20.1.2" "172.20.1.3" "172.20.1.4"]
  - worker nodes: ["172.20.1.5"]
> Current HeimdallOS API CA:
  subject:     O=talos
  key:         ECDSA (the private key is not shown)
  fingerprint: SHA256:AF:B4:F3:C7:...
  valid:       2026-12-31 to 2036-12-28
> New HeimdallOS API CA:
  ...
> Verifying connectivity with existing PKI:
  - 172.20.1.2: OK (dry-run)
  - 172.20.1.3: OK (dry-run)
  - 172.20.1.4: OK (dry-run)
  - 172.20.1.5: OK (dry-run)
> Adding new HeimdallOS API CA as accepted...
  - 172.20.1.2: skipped (dry-run)
  ...
> Dry-run mode enabled, no changes were made to the cluster, re-run with `--dry-run=false` to apply the changes.
> Starting Kubernetes API PKI rotation, dry-run mode true...
  ...
> Dry-run mode enabled, no changes were made to the cluster, re-run with `--dry-run=false` to apply the changes.
```

The output shows the fingerprints of the CAs and no private keys. HeimdallOS versions before the fix of [HeimdallOS/heimdall#61](https://github.com/HeimdallOS/heimdall/issues/61) printed the keys as well, even in a dry run. With such a version, do not run the command where its output is recorded.

### Give other clients time to learn the new CA

Your own `talosctl` gets a new configuration from this command. Other clients that verify the nodes, for example a monitoring system or a pod with [the published machine CA](/docs/how-to/publish-machine-ca/), have to learn the new CA before the nodes switch to it. The command helps with this in two ways:

- It writes the certificate of the new CA to `talos-ca.crt`, next to the new `talosconfig`, before it changes anything. To write it somewhere else, for example into the directory from which your monitoring system reads its CA, give the path with `--new-ca-output`. The command creates missing directories.
- With `--wait-before-switch` it waits between the first and the second step. During that time the nodes accept both CAs and still show certificates of the old one.

In our tests it took up to 70 seconds until a pod saw the changed ConfigMap, so five minutes leave enough room for pods. Choose the time by your slowest client.

If the key of the old CA has leaked, do not wait. Until the last step the old key gives full access to the nodes.

### Run the rotation

Keep copies of the old client configurations before you start, so that you can check afterwards that they no longer work. Then run the rotation with `--dry-run=false`. The `--output` flag names the file for the new `talosconfig`; the default is `talosconfig` in the current directory.

```console
$ cp ~/.talos/config old.talosconfig
$ cp ~/.kube/config old.kubeconfig
$ talosctl -n 172.20.1.2 rotate-ca --control-plane-nodes 172.20.1.2,172.20.1.3,172.20.1.4 --worker-nodes 172.20.1.5 --dry-run=false --output new.talosconfig --wait-before-switch 3m
> Starting HeimdallOS API PKI rotation, dry-run mode false...
...
> Writing the certificate of the new HeimdallOS API CA to "talos-ca.crt"
> Generating new talosconfig...
> Verifying connectivity with existing PKI:
  - 172.20.1.2: OK (version v1.15.0-e2e.315)
  ...
> Adding new HeimdallOS API CA as accepted...
  - 172.20.1.2: OK
  ...
> Verifying connectivity with new client cert, but old server CA:
  - 172.20.1.2: OK (version v1.15.0-e2e.315)
  ...
> Writing new talosconfig to "new.talosconfig", until the rotation is done it trusts both HeimdallOS API CAs
> Waiting 3m0s before switching to the new HeimdallOS API CA...
```

The new `talosconfig` exists from this moment on and works with both CAs, so you keep access to the nodes even if the command is interrupted later. While it waited, we looked at the cluster from a second terminal. The published ConfigMap held both CAs, a pod that verifies the worker every two seconds had both of them too, and the old and the new `talosconfig` worked:

```console
$ kubectl -n node-tools get configmap machine-ca.crt -o jsonpath='{.data.ca\.crt}' | grep -c BEGIN
2
$ kubectl -n node-tools logs client --tail 3
11:14:41 CAs=2 ok
11:14:43 CAs=2 ok
11:14:45 CAs=2 ok
$ openssl x509 -in talos-ca.crt -noout -subject -dates
subject=O=talos
notBefore=Dec 31 11:13:20 2026 GMT
notAfter=Dec 28 11:13:20 2036 GMT
$ talosctl --talosconfig old.talosconfig -n 172.20.1.2 version --short
Client:
HeimdallOS v1.15.0-e2e.315
Server:
	NODE:        172.20.1.2
	Tag:         v1.15.0-e2e.315
	...
$ talosctl --talosconfig new.talosconfig -n 172.20.1.2 version --short
Client:
HeimdallOS v1.15.0-e2e.315
Server:
	NODE:        172.20.1.2
	Tag:         v1.15.0-e2e.315
	...
```

Three minutes later the command went on by itself:

```console
> Making new HeimdallOS API CA the issuing CA, old HeimdallOS API CA the accepted CA...
  - 172.20.1.2: OK
  ...
> Verifying connectivity with new PKI:
  - 172.20.1.2: OK (version v1.15.0-e2e.315)
  ...
> Removing old HeimdallOS API CA from the accepted CAs...
  - 172.20.1.2: OK
  ...
> Writing new talosconfig to "new.talosconfig"
> Starting Kubernetes API PKI rotation, dry-run mode false...
...
> Making new Kubernetes CA the issuing CA, old Kubernetes CA the accepted CA...
  ...
> Waiting for control plane static pods to be updated...
[2026-12-31 11:16:28] [INFO] retrying error: 172.20.1.2: kube-apiserver: pod is not ready
  - 172.20.1.2: kube-apiserver OK
  - 172.20.1.2: kube-controller-manager OK
  ...
> Removing old Kubernetes CA from the accepted CAs...
  ...
> Verifying connectivity with new PKI...
[2026-12-31 11:16:47] [INFO] retrying error: nodes not ready: ["e2e-qemu-controlplane-2" "e2e-qemu-controlplane-3"]
[2026-12-31 11:16:48] [INFO] retrying error: nodes not ready: ["e2e-qemu-worker-1"]
 - OK (4 nodes ready)
...
> Kubernetes CA rotation done, new 'kubeconfig' can be fetched with `talosctl kubeconfig`.
```

The `retrying error` lines are expected. The Kubernetes control plane pods restart with certificates of the new CA, and the nodes report `NotReady` for a few seconds while the kubelets reconnect.

![A dry run and the rotation of both CAs, pauses shortened to three seconds](rotate.gif)

Recordings: [talosconfig.cast](talosconfig.cast) for the first part of this page, [rotate.cast](rotate.cast) and the second terminal, [rotate-second-terminal.cast](rotate-second-terminal.cast).

## Check the result

The new `talosconfig` works on every node:

```console
$ talosctl --talosconfig new.talosconfig -n 172.20.1.2,172.20.1.5 version --short
Client:
HeimdallOS v1.15.0-e2e.315
Server:
	NODE:        172.20.1.5
	Tag:         v1.15.0-e2e.315
	...
	NODE:        172.20.1.2
	Tag:         v1.15.0-e2e.315
	...
```

The old configurations no longer work. This includes `admin.talosconfig`, which we issued earlier on this page, because the old CA signed it:

```console
$ timeout 20 talosctl --talosconfig old.talosconfig -n 172.20.1.2 version --short
Client:
HeimdallOS v1.15.0-e2e.315
Server:
error getting version from node 172.20.1.2: rpc error: code = Unavailable desc = connection error: desc = "transport: authentication handshake failed: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
$ timeout 20 talosctl --talosconfig admin.talosconfig -n 172.20.1.2 version --short
...
error getting version from node 172.20.1.2: rpc error: code = Unavailable desc = connection error: desc = "transport: authentication handshake failed: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
$ kubectl --kubeconfig old.kubeconfig get nodes --request-timeout=10s
Unable to connect to the server: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
```

Make the new `talosconfig` your default, fetch a new kubeconfig, and run the health check:

```console
$ cp new.talosconfig ~/.talos/config
$ talosctl -n 172.20.1.2 kubeconfig --force
$ kubectl get nodes
NAME                      STATUS   ROLES           AGE   VERSION
e2e-qemu-controlplane-1   Ready    control-plane   11m   v1.38.0
e2e-qemu-controlplane-2   Ready    control-plane   11m   v1.38.0
e2e-qemu-controlplane-3   Ready    control-plane   11m   v1.38.0
e2e-qemu-worker-1         Ready    <none>          11m   v1.38.0
$ talosctl -n 172.20.1.2 health --wait-timeout 5m
discovered nodes: ["172.20.1.5" "172.20.1.2" "172.20.1.3" "172.20.1.4"]
waiting for etcd to be healthy: ...
waiting for etcd to be healthy: OK
...
waiting for all k8s nodes to report schedulable: OK
```

The web service answered all 356 requests of our script, which ran from just before the rotation until two minutes after it. The pod with the published CA verified the worker 190 times in the same period and never failed. Pods keep running through it, because the kubelets and the service account tokens keep working; clients that use an old kubeconfig or `talosconfig` lose access. Hand out new configurations to everyone who needs them, issued with `talosctl config new` from the new `talosconfig`.

`rotate-ca` rotates the HeimdallOS API and Kubernetes CAs by default. The etcd CA is rotated only with `--etcd`, and only on clusters whose machine configuration keeps the etcd CA in a separate `EtcdCAConfig` document.

Recording: [rotate-check.cast](rotate-check.cast).

## If the rotation is interrupted

You can stop the command with Ctrl+C, and it can fail halfway because a node goes away. After that some nodes may already accept or use the new CA. The saved `talosconfig` trusts both CAs, so it still connects to all of them. We interrupted a rotation of the HeimdallOS API CA while it waited:

```console
$ talosctl -n 172.20.1.2 rotate-ca --control-plane-nodes 172.20.1.2,172.20.1.3,172.20.1.4 --worker-nodes 172.20.1.5 --kubernetes=false --dry-run=false --output second.talosconfig --wait-before-switch 10m
...
> Waiting 10m0s before switching to the new HeimdallOS API CA...
Signal received, aborting, press Ctrl+C once again to abort immediately...
> The rotation did not finish, use the talosconfig in "second.talosconfig" to access the nodes, it works with the old and the new HeimdallOS API CA
error rotating HeimdallOS API CA: interrupted before switching to the new HeimdallOS API CA, the nodes still use the old one: context canceled
```

Run the command again to get to a clean state. If the nodes had already switched, pass the saved file with `--talosconfig`. The second run creates another new CA. The CA from the interrupted run stays among the accepted CAs, and whoever has its key can still access the nodes. A dry run shows such a CA at the end of its output:

```console
$ talosctl -n 172.20.1.2 rotate-ca --control-plane-nodes 172.20.1.2,172.20.1.3,172.20.1.4 --worker-nodes 172.20.1.5 --kubernetes=false
...
> The nodes still accept other HeimdallOS API CAs, a client certificate issued by one of them gives access to the HeimdallOS API:
  - subject:     O=talos
    key:         ECDSA (the private key is not shown)
    fingerprint: SHA256:98:A3:EE:AB:...
    valid:       2026-12-31 to 2036-12-28
    nodes:       172.20.1.2, 172.20.1.3, 172.20.1.4, 172.20.1.5
> An interrupted rotation leaves such a CA. If nobody needs it, add `--remove-other-cas` to the next rotation, or remove it from machine.acceptedCAs of these nodes.
> Dry-run mode enabled, no changes were made to the cluster, re-run with `--dry-run=false` to apply the changes.
```

Add `--remove-other-cas` to remove every other accepted CA together with the old one. It is not the default, because somebody may have added a CA on purpose:

```console
$ talosctl -n 172.20.1.2 rotate-ca --control-plane-nodes 172.20.1.2,172.20.1.3,172.20.1.4 --worker-nodes 172.20.1.5 --kubernetes=false --dry-run=false --output third.talosconfig --remove-other-cas
...
> Other HeimdallOS API CAs removed from the accepted CAs:
  - subject:     O=talos
    key:         ECDSA (the private key is not shown)
    fingerprint: SHA256:98:A3:EE:AB:...
    valid:       2026-12-31 to 2036-12-28
    nodes:       172.20.1.2, 172.20.1.3, 172.20.1.4, 172.20.1.5
> Writing new talosconfig to "third.talosconfig"
```

After that the configuration from the interrupted run no longer worked:

```console
$ timeout 20 talosctl --talosconfig second.talosconfig -n 172.20.1.2 version --short
Client:
HeimdallOS v1.15.0-e2e.315
Server:
error getting version from node 172.20.1.2: rpc error: code = Unavailable desc = connection error: desc = "transport: authentication handshake failed: tls: failed to verify certificate: x509: certificate signed by unknown authority ...
```

Recording: [rotate-interrupted.cast](rotate-interrupted.cast).

## Undo

You cannot undo a CA rotation: the old CA is removed from the nodes at the end, and the command does not keep it. To replace a CA you do not trust, rotate again.

## Troubleshooting

`rotate-ca` stops at `Verifying connectivity with existing PKI`
: One of the nodes you listed does not answer, or you left a node out. The command must reach every node, because a node it skips keeps only the old CA and loses contact with the rest of the cluster. Bring the node back or remove it from the cluster before you rotate.

`x509: certificate signed by unknown authority` after the rotation
: The client still uses a configuration from before the rotation. Use the `talosconfig` written by `--output`, and fetch the kubeconfig again with `talosctl kubeconfig --force`.

`PermissionDenied desc = not authorized`
: The `talosconfig` has a role that does not allow the call, as with the `os:reader` configuration above. Check the role with `talosctl config info`.

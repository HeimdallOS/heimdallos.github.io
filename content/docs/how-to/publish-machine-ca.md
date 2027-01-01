---
title: Verify nodes from a pod
description: Publish the CA of the HeimdallOS API in a ConfigMap or a ClusterTrustBundle, so that pods can verify the certificates of the nodes instead of skipping the check.
weight: 145
verified: v1.15.0-e2e.315, 2026-12-31
---
Every HeimdallOS node answers on port 50000 with a certificate signed by the HeimdallOS API CA. The CA of Kubernetes, which every pod gets with its service account, does not help to verify that certificate. A pod that connects to the nodes needs the other CA. Without it, people copy the certificate into a Secret by hand, which breaks at the next CA rotation, or they switch the verification off.

The control plane nodes can publish the CA certificate in Kubernetes and keep it up to date. They publish certificates only, never a key, and nothing is published until you ask for it.

We recorded this page on 31 December 2026 on a cluster of three control plane nodes (172.20.1.2 to 172.20.1.4) and one worker (172.20.1.5) in QEMU, running a test build of HeimdallOS and Kubernetes v1.38.0. The ConfigMap ships in the first release after [HeimdallOS/heimdall#227](https://github.com/HeimdallOS/heimdall/pull/227), and the ClusterTrustBundle in the first release after [HeimdallOS/heimdall#228](https://github.com/HeimdallOS/heimdall/pull/228).

## Before you start

You need `talosctl` with an `os:admin` `talosconfig`, and `kubectl`. Decide how the pods get the certificate:

| | ConfigMap `machine-ca.crt` | ClusterTrustBundle `heimdall-machine-ca` |
|---|---|---|
| Who can mount it | pods in the namespaces you list | pods in every namespace |
| Kubernetes version | any version HeimdallOS supports | 1.33 or later |
| Who can change it | anyone who may write ConfigMaps in the namespace, for up to a minute | cluster administrators |

If you are not sure, take the ClusterTrustBundle on Kubernetes 1.37 or later, and the ConfigMap on older versions. In Kubernetes 1.33 to 1.36 the ClusterTrustBundle is a beta feature that is off by default. HeimdallOS switches it on for you there, which restarts kube-apiserver and the kubelet once, and it needs the document on the workers as well.

## Publish the certificate

One document covers both ways. We turned on both to show them here:

```console
$ cat machine-ca.yaml
apiVersion: v1alpha1
kind: KubeMachineCAConfig
configMap:
  namespaces:
    - node-tools
clusterTrustBundle: true
```

Apply it to all control plane nodes, with the same list of namespaces on each:

```console
$ talosctl -n 172.20.1.2,172.20.1.3,172.20.1.4 patch machineconfig --patch @machine-ca.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 172.20.1.2
Applied configuration without a reboot
...
$ kubectl -n node-tools get configmap machine-ca.crt
NAME             DATA   AGE
machine-ca.crt   1      13s
$ kubectl -n node-tools get configmap machine-ca.crt -o jsonpath='{.data.ca\.crt}' | openssl x509 -noout -subject -dates
subject=O=talos
notBefore=Dec 31 11:03:45 2026 GMT
notAfter=Dec 28 11:03:45 2036 GMT
```

A namespace on the list may be created later. The nodes then add the ConfigMap within a minute. The name `machine-ca.crt` is reserved in these namespaces: if you have a ConfigMap with that name, the nodes overwrite it.

## Verify a node with the ConfigMap

This pod mounts the ConfigMap, connects to the worker and verifies its certificate, including the IP address in it:

```console
$ cat check-node.yaml
apiVersion: v1
kind: Pod
metadata:
  name: check-node
  namespace: node-tools
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 65534
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: openssl
      image: docker.io/alpine/openssl:3.5.10
      command: [sh, -c]
      args:
        - |
          openssl s_client -connect 172.20.1.5:50000 -verify_ip 172.20.1.5 \
            -CAfile /etc/machine-ca/ca.crt -verify_return_error -brief </dev/null 2>&1 |
            awk '{print} /^Verification: OK/ {ok = 1} END {exit !ok}'
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: [ALL]}
      volumeMounts:
        - {name: machine-ca, mountPath: /etc/machine-ca}
  volumes:
    - name: machine-ca
      configMap:
        name: machine-ca.crt
$ kubectl apply -f check-node.yaml
pod/check-node created
$ kubectl -n node-tools wait pod/check-node --for=jsonpath='{.status.phase}'=Succeeded --timeout=3m
pod/check-node condition met
$ kubectl -n node-tools logs check-node
Connecting to 172.20.1.5
Can't use SSL_get_servername
CONNECTION ESTABLISHED
Protocol version: TLSv1.3
...
Peer certificate: CN=e2e-qemu-worker-1
...
Verification: OK
Negotiated TLS1.3 group: X25519MLKEM768
281BDE38A07F0000:error:0A00045C:SSL routines:ssl3_read_bytes:tlsv13 alert certificate required:ssl/record/rec_layer_s3.c:918:SSL alert number 116
```

`Verification: OK` is the line that counts. The error after it is expected: the node now asks the pod for a client certificate, and the pod has none. The CA lets a pod check who the node is. It does not give the pod access to the node.

With the wrong CA the same check fails. Here the pod used the CA of Kubernetes from its service account:

```console
$ kubectl -n node-tools logs check-node-wrong-ca
Connecting to 172.20.1.5
Can't use SSL_get_servername
depth=0 CN=e2e-qemu-worker-1
verify error:num=20:unable to get local issuer certificate
281B7B5CFD7E0000:error:0A000086:SSL routines:tls_post_process_server_certificate:certificate verify failed:ssl/statem/statem_clnt.c:2124:
```

## Verify a node with the ClusterTrustBundle

The ClusterTrustBundle is one object for the whole cluster. A pod in any namespace mounts it as a projected volume:

```console
$ kubectl get clustertrustbundle heimdall-machine-ca
NAME                  SIGNERNAME
heimdall-machine-ca   <none>
$ tail -n 9 check-node-bundle.yaml
      volumeMounts:
        - {name: machine-ca, mountPath: /etc/machine-ca}
  volumes:
    - name: machine-ca
      projected:
        sources:
          - clusterTrustBundle:
              name: heimdall-machine-ca
              path: ca.crt
$ kubectl apply -f check-node-bundle.yaml
pod/check-node-bundle created
$ kubectl -n node-tools wait pod/check-node-bundle --for=jsonpath='{.status.phase}'=Succeeded --timeout=3m
pod/check-node-bundle condition met
$ kubectl -n node-tools logs check-node-bundle
...
Verification: OK
...
```

![Publishing the CA and verifying a node from two pods, pauses shortened to three seconds](machine-ca.gif)

Recordings: [machine-ca.cast](machine-ca.cast) and, with the wrong CA, [machine-ca-wrong.cast](machine-ca-wrong.cast).

## During a CA rotation

While `talosctl rotate-ca` replaces the HeimdallOS API CA, the ConfigMap and the bundle hold two certificates, the old one and the new one. The kubelet updates mounted files with a delay, up to 70 seconds in our tests. A program that reads the file only at its start does not see the new CA until it restarts. Use `--wait-before-switch` to give the pods time, as [Rotate certificates and the cluster CA](/docs/how-to/rotate-certificates/) describes. We kept a pod running through a rotation that waited three minutes. It read the file again for every connection, connected to the worker about every two seconds, and all 190 checks succeeded.

Mount the whole directory, as in the pod above. Kubernetes does not update a file mounted with `subPath`.

## Undo

Delete the document from the control plane nodes. They remove the ConfigMaps and the bundle:

```console
$ cat machine-ca-off.yaml
apiVersion: v1alpha1
kind: KubeMachineCAConfig
$patch: delete
$ talosctl -n 172.20.1.2,172.20.1.3,172.20.1.4 patch machineconfig --patch @machine-ca-off.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 172.20.1.2
Applied configuration without a reboot
...
$ kubectl -n node-tools get configmap machine-ca.crt
Error from server (NotFound): configmaps "machine-ca.crt" not found
$ kubectl get clustertrustbundle heimdall-machine-ca
Error from server (NotFound): clustertrustbundles.certificates.k8s.io "heimdall-machine-ca" not found
```

A new pod that mounts one of them does not start any more, so remove the volume from your workloads first.

On Kubernetes 1.33 to 1.36 the bundle can outlive the document. Removing the document also takes away the settings with which HeimdallOS switched the ClusterTrustBundle feature on, and when kube-apiserver restarts without it before a node has deleted the bundle, the bundle stays in etcd, where `kubectl` cannot see it. The control plane nodes keep checking once a minute and delete the bundle as soon as kube-apiserver serves ClusterTrustBundle again, for example after an upgrade to Kubernetes 1.37. Until then the bundle is not used by anything. We recorded this page on Kubernetes v1.38.0, so the recording does not show this case.

Recording: [machine-ca-off.cast](machine-ca-off.cast).

## Troubleshooting

`unable to get local issuer certificate`
: The pod verifies the node with another CA, often the one of Kubernetes in `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`. Point the client to the file from `machine-ca.crt` or from the bundle.

A pod stays in `ContainerCreating` because the ConfigMap `machine-ca.crt` is not found
: The namespace of the pod is not in `configMap.namespaces`, or only a worker has the document. The control plane nodes create the ConfigMap.

`tlsv13 alert certificate required`
: The certificate of the node is fine. The HeimdallOS API wants a client certificate, which you issue with `talosctl config new`.

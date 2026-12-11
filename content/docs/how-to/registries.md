---
title: Use registry mirrors, a pull-through cache and a private registry
description: Send image pulls through a local cache, and let nodes pull from a private registry that uses its own certificate and a password.
weight: 60
---
Every node pulls container images itself: the Kubernetes images when it boots, and the images of your pods afterwards. By default it pulls them from the registries named in the image references, such as Docker Hub. A mirror changes where the node goes for a registry, for example to a cache in your own network that downloads each image once and serves it to every node, which saves traffic and avoids the pull limits of public registries. A private registry needs something else: the node has to trust its certificate and send a password. Both are documents in the machine configuration, and this guide sets them up on a running cluster.

!!! note "Which images this page uses"
    This guide was recorded on 11 December 2026 with `talosctl` built from [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) at commit [11b437f](https://github.com/HeimdallOS/heimdall/commit/11b437f84167fa0a5ae7b957d68d5b38a73a14ff) and nodes installed from `ghcr.io/heimdallos/installer:v1.15.0-dev.8`, a test build made before the first release. All output on this page comes from that run; the recording is [registries.cast](registries.cast).

## Before you start

You need a running cluster, `talosctl` and `kubectl` access to it, and a machine that every node can reach on the network, where the registries run. In this guide that machine is the QEMU host of a cluster created as in the [first cluster tutorial](/docs/tutorials/first-cluster/): the host has the address `10.5.0.1` on the cluster network, and the nodes are `10.5.0.2` to `10.5.0.5`. The registries run in Docker with the `registry:2` image; any registry that speaks the OCI distribution API, such as Harbor, works the same way. The host also needs [crane](https://github.com/google/go-containerregistry/tree/main/cmd/crane) and `openssl`.

Registry settings apply to the node where they are configured, so every patch below goes to all nodes at once:

```console
$ ALL=10.5.0.2,10.5.0.3,10.5.0.4,10.5.0.5
```

## Cache Docker Hub in your network

Start a registry in proxy mode. It forwards each request it cannot answer to Docker Hub and keeps the result:

```console
$ docker run -d --name cache-docker-io -p 5001:5000 -e REGISTRY_PROXY_REMOTEURL=https://registry-1.docker.io registry:2
Unable to find image 'registry:2' locally
2: Pulling from library/registry
...
Status: Downloaded newer image for registry:2
3fd72ca6baf6ffdd87d468a1f5444f71248994c3d86baca67d0aa2b1b8d15235
```

Then tell the nodes to pull `docker.io` images from it. A [RegistryMirrorConfig](/docs/reference/configuration/cri/registrymirrorconfig/) document is named after the registry it mirrors and lists the mirror endpoints in order of preference:

```console
$ cat mirror.yaml
apiVersion: v1alpha1
kind: RegistryMirrorConfig
name: docker.io
endpoints:
  - url: http://10.5.0.1:5001
$ talosctl -n $ALL patch machineconfig --patch @mirror.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.3
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.4
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
```

The `http://` scheme tells the node that the mirror has no TLS. If no mirror answers, the node falls back to the original registry; set `skipFallback: true` in the document to forbid that, for example in a network without internet access.

To check the cache, start a pod with an image from Docker Hub and look at what the cache stored:

```console
$ kubectl run cache-test --image=docker.io/library/busybox:1.37 --restart=Never -- sleep 3600
pod/cache-test created
$ kubectl wait --for=condition=Ready pod/cache-test --timeout=120s
pod/cache-test condition met
$ curl -s http://localhost:5001/v2/_catalog
{"repositories":["library/busybox"]}
$ docker logs cache-docker-io 2>&1 | grep -o 'GET /v2/library/busybox[^ ]*' | sort -u | head -5
GET /v2/library/busybox/blobs/sha256:30ecbe1509090b38ef3260f3609d64d8261230464eaa4d235901db496e9647fb?ns=docker.io
GET /v2/library/busybox/blobs/sha256:68fe9bff2ad4ad46da3e58db03faa64eb73c0ff16d546b0c42539eaa9854cb7f?ns=docker.io
GET /v2/library/busybox/manifests/sha256:66a6306db78bf2dbf3487f293aa8d6990d8e506fdffab9cc43fe422becf886e4?ns=docker.io
GET /v2/library/busybox/manifests/sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec?ns=docker.io
```

The node sent its requests to the cache, and the `ns=docker.io` parameter shows which registry it was mirroring. `kubectl run` also printed a warning that the pod would violate the `restricted` Pod Security standard, which the cluster enforces as a warning only; we left it out above and in the next section.

Images of other registries, such as `ghcr.io` or `registry.k8s.io`, still come from the internet. Run one proxy per registry and add one `RegistryMirrorConfig` document for each.

## Pull from a private registry with its own certificate and a password

For this part the host runs a second registry, which requires a password and serves TLS with a self-signed certificate, as an internal registry often does:

```console
$ openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=10.5.0.1 -addext subjectAltName=IP:10.5.0.1 -keyout ~/registry/certs/tls.key -out ~/registry/certs/tls.crt 2>/dev/null
$ docker run --rm --entrypoint htpasswd httpd:2 -Bbn lab s3cret > ~/registry/auth/htpasswd
$ docker run -d --name private -p 5002:5000 -v ~/registry/auth:/auth -v ~/registry/certs:/certs \
    -e REGISTRY_AUTH=htpasswd -e REGISTRY_AUTH_HTPASSWD_REALM=lab -e REGISTRY_AUTH_HTPASSWD_PATH=/auth/htpasswd \
    -e REGISTRY_HTTP_TLS_CERTIFICATE=/certs/tls.crt -e REGISTRY_HTTP_TLS_KEY=/certs/tls.key registry:2
db69662c5a025bcddaa6c5ade6136f65fa1f0e88549f224f6663903ff78b7d0c
$ crane auth login 10.5.0.1:5002 -u lab -p s3cret
...
$ crane copy --insecure docker.io/library/nginx:alpine 10.5.0.1:5002/team/nginx:alpine
2026/12/11 13:36:54 Copying from docker.io/library/nginx:alpine to 10.5.0.1:5002/team/nginx:alpine
...
2026/12/11 13:37:17 10.5.0.1:5002/team/nginx:alpine: digest: sha256:15306c4d74667b1bc983f3683fd35331b2eceb1325c860df6905b568b3a0ebbb size: 10349
```

A pod with this image fails before the nodes are configured, because the nodes do not trust the certificate:

```console
$ kubectl run private-test --image=10.5.0.1:5002/team/nginx:alpine --restart=Never
pod/private-test created
$ sleep 20; kubectl get events --field-selector involvedObject.name=private-test -o custom-columns=REASON:.reason,MESSAGE:.message | grep -m2 -E 'Failed'
Failed      Failed to pull image "10.5.0.1:5002/team/nginx:alpine": failed to pull and unpack image "10.5.0.1:5002/team/nginx:alpine": failed to resolve reference "10.5.0.1:5002/team/nginx:alpine": failed to do request: Head "https://10.5.0.1:5002/v2/team/nginx/manifests/alpine": tls: failed to verify certificate: x509: certificate signed by unknown authority
Failed      Error: ErrImagePull
```

Two documents fix this, both named after the registry host and port. [RegistryAuthConfig](/docs/reference/configuration/cri/registryauthconfig/) holds the user name and password, and [RegistryTLSConfig](/docs/reference/configuration/cri/registrytlsconfig/) holds the certificate of the authority that signed the registry's certificate; for a self-signed certificate it is the certificate itself. The patch is built from the certificate file:

```console
$ cat private.yaml
apiVersion: v1alpha1
kind: RegistryAuthConfig
name: 10.5.0.1:5002
username: lab
password: s3cret
---
apiVersion: v1alpha1
kind: RegistryTLSConfig
name: 10.5.0.1:5002
ca: |
  -----BEGIN CERTIFICATE-----
  MIIDGDCCAgCgAwIBAgIUHiRsSxjEt0wsbVxicOiQqnaZAmkwDQYJKoZIhvcNAQEL
  ...
  g9y3BqcG5lQcWdyhvUPxCjIxgaw46fkfhGIbKQ==
  -----END CERTIFICATE-----
$ talosctl -n $ALL patch machineconfig --patch @private.yaml
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.2
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.3
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.4
Applied configuration without a reboot
patched MachineConfigs.config.talos.dev/v1alpha1 at the node 10.5.0.5
Applied configuration without a reboot
$ kubectl delete pod private-test && kubectl run private-test --image=10.5.0.1:5002/team/nginx:alpine --restart=Never
pod "private-test" deleted from default namespace
pod/private-test created
$ kubectl wait --for=condition=Ready pod/private-test --timeout=120s
pod/private-test condition met
```

The password is stored in the machine configuration as plain text, so anyone who can read the configuration through the node API can read it too. Give the nodes an account that can only pull. If you cannot add the certificate authority, `insecureSkipVerify: true` in `RegistryTLSConfig` turns certificate checks off for that registry, but then the node cannot tell your registry from an impostor.

The node combines all registry documents into one resource, which changes its version each time the settings change:

```console
$ talosctl -n 10.5.0.5 get registryconfigs
NODE       NAMESPACE   TYPE             ID           VERSION
10.5.0.5   cri         RegistryConfig   registries   3
```

![Setting up the cache and the private registry, played at twice the real speed](registries.gif)

## Undo the changes

Delete the test pods with `kubectl delete pod cache-test private-test`. To stop using the cache or the private registry, apply a patch with the header of each document and `$patch: delete`, for example:

```yaml
apiVersion: v1alpha1
kind: RegistryMirrorConfig
name: docker.io
$patch: delete
```

## Troubleshooting

**`x509: certificate signed by unknown authority`.** The node does not trust the registry's certificate. Add a `RegistryTLSConfig` document whose `name` is exactly the host and port in the image reference, here `10.5.0.1:5002`, with the authority's certificate in `ca`.


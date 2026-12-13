---
title: Diagnose the network from a node
description: Ping a host, trace the route to it, look a name up through the node's DNS servers and check an HTTPS endpoint, all from the node itself with talosctl diag, without a debug pod.
weight: 60
verified: v1.15.0-e2e.77, 2026-12-11
---
`talosctl diag` runs network checks on the node itself and prints what came back: `ping` sends ICMP echo requests, `traceroute` shows the routers on the way to a host, `resolve` asks the DNS servers that the node uses, and `http` connects to an endpoint and times every step from the name lookup to the response body. The checks need neither Kubernetes nor a container image, so they work when the cluster is down, when the image you would run in a debug pod cannot be pulled, and before the node has joined a cluster. They send traffic and change nothing on the node, so there is nothing to undo afterwards.

!!! note "Which build this page uses"
    This guide was recorded on 11 December 2026 in the end-to-end test of [HeimdallOS/heimdall#56](https://github.com/HeimdallOS/heimdall/pull/56), the change that adds the diagnostics API. `talosctl` and the node images were built from commit [ab77985](https://github.com/HeimdallOS/heimdall/commit/ab779855bbb8508651f31e2f4bd77c282424af14) as the test build `v1.15.0-e2e.77`. The cluster ran in QEMU with one control plane node at `172.20.1.2` and one worker at `172.20.1.3`. All output on this page comes from that run, and each section links its recording.

## Before you start

You need:

- a node that runs a HeimdallOS build with the diagnostics API. Talos nodes and HeimdallOS builds up to `v1.15.0-heimdall.1` do not have it;
- `talosctl` built from the same source, because older clients have no `diag` command;
- a `talosconfig` with the `os:operator` or `os:admin` role. The `os:reader` role cannot run the checks, because they send traffic from the node.

Every check runs on one node, which you choose with `-n`. In the examples the worker `172.20.1.3` checks the control plane node, a public address and a public registry.

## Ping a host

Ping the control plane node from the worker:

```console
$ talosctl -n 172.20.1.3 diag ping 172.20.1.2
PING 172.20.1.2 (172.20.1.2) 56 bytes of data.
64 bytes from 172.20.1.2: icmp_seq=1 ttl=64 time=2.987 ms
64 bytes from 172.20.1.2: icmp_seq=2 ttl=64 time=2.885 ms
64 bytes from 172.20.1.2: icmp_seq=3 ttl=64 time=1.753 ms
64 bytes from 172.20.1.2: icmp_seq=4 ttl=64 time=2.464 ms

--- 172.20.1.2 ping statistics ---
4 packets transmitted, 4 received, 0% packet loss
rtt min/avg/max/mdev = 1.753/2.522/2.987/0.485 ms
```

The command sends four requests one second apart, as `ping` does. `--count` and `--interval` change that, with at most 1000 requests and at least 200 ms between them.

The node picks the outgoing link from its routes. To test one link in particular, for example the uplink of a node with several network cards, find the name of the link that holds the node's address and send from it with `--interface`:

```console
$ talosctl -n 172.20.1.3 get addresses
NODE         NAMESPACE   TYPE            ID                                          VERSION   ADDRESS                        LINK
172.20.1.3   network     AddressStatus   cni0/10.244.0.1/24                          1         10.244.0.1/24                  cni0
...
172.20.1.3   network     AddressStatus   enp0s7/172.20.1.3/24                        1         172.20.1.3/24                  enp0s7
...
$ talosctl -n 172.20.1.3 diag ping --count 3 --interval 200ms --interface enp0s7 1.1.1.1
PING 1.1.1.1 (1.1.1.1) 56 bytes of data.
64 bytes from 1.1.1.1: icmp_seq=1 ttl=55 time=4.087 ms
64 bytes from 1.1.1.1: icmp_seq=2 ttl=55 time=4.254 ms
64 bytes from 1.1.1.1: icmp_seq=3 ttl=55 time=7.275 ms

--- 1.1.1.1 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss
rtt min/avg/max/mdev = 4.087/5.206/7.275/1.465 ms
```

When nothing answers, each request is reported as lost and the command ends with an error. Nothing in the test network had the address `172.20.1.99`:

```console
$ talosctl -n 172.20.1.3 diag ping --count 2 172.20.1.99
PING 172.20.1.99 (172.20.1.99) 56 bytes of data.
no reply for icmp_seq=1
no reply for icmp_seq=2

--- 172.20.1.99 ping statistics ---
2 packets transmitted, 0 received, 100% packet loss
no reply from 172.20.1.99
```

![Pinging the control plane node, a public address from one link, and an address where nothing answers](ping.gif)

Recording: [ping.cast](ping.cast).

## Trace the route to a host

`diag traceroute` sends probes with a growing TTL and prints the router that answers at each hop. By default the probes are UDP datagrams to high ports; `--icmp` sends ICMP echo requests instead, which pass firewalls that drop UDP. Here the worker traces the route to `1.1.1.1` both ways, with at most eight hops:

```console
$ talosctl -n 172.20.1.3 diag traceroute --max-hops 8 1.1.1.1
traceroute to 1.1.1.1 (1.1.1.1), 8 hops max, UDP probes
 1   172.20.1.1  5.607 ms  0.887 ms  2.386 ms
 2  * * *
 3   10.43.250.10  5.806 ms  1.378 ms  0.544 ms
 4   10.43.250.1  1.831 ms  1.535 ms  2.209 ms
 5   104.234.254.17  4.756 ms  2.016 ms  2.463 ms
 6   185.241.149.61  2.861 ms  2.539 ms  2.092 ms
 7  * * *
 8  * * *
$ talosctl -n 172.20.1.3 diag traceroute --icmp --max-hops 8 1.1.1.1
traceroute to 1.1.1.1 (1.1.1.1), 8 hops max, ICMP probes
 1   172.20.1.1  1.262 ms  0.408 ms  0.630 ms
 2  * * *
 3   10.43.250.10  8.981 ms  0.911 ms  1.025 ms
 4   10.43.250.1  2.689 ms  4.343 ms  1.943 ms
 5   104.234.254.17  2.142 ms  1.836 ms  2.060 ms
 6   185.241.149.61  6.307 ms  3.266 ms  6.846 ms
 7  * * *
 8  *  10.10.92.1  934.064 ms  596.058 ms
```

The first hop is the gateway of the QEMU network on the test machine. A `*` means that no router answered that probe within the timeout, one second by default. The router at hop 2 answered neither kind of probe in our run, while the routers after it did, so the path went on past it. The trace stopped at the eighth hop because of `--max-hops 8`; without the flag it goes up to 30 hops and ends earlier when the target answers.

![Tracing the route to 1.1.1.1 with UDP and with ICMP probes](traceroute.gif)

Recording: [traceroute.cast](traceroute.cast).

## Look a name up through the node's DNS servers

A node that cannot pull images often cannot resolve the registry. `diag resolve` sends the query to the DNS servers that the node itself uses, in the order the node asks them. These servers are listed in the `ResolverStatus` resource:

```console
$ talosctl -n 172.20.1.3 get resolvers
NODE         NAMESPACE   TYPE             ID          VERSION   RESOLVERS                                                      SEARCH DOMAINS
172.20.1.3   network     ResolverStatus   resolvers   2         ["172.20.1.1","2606:4700:4700::1111","2001:4860:4860::8888"]   []
$ talosctl -n 172.20.1.3 diag resolve registry.k8s.io
registry.k8s.io A via 172.20.1.1:53: NOERROR in 12.141 ms, used by the node
    registry.k8s.io.	30	A	34.96.108.209
registry.k8s.io AAAA via 172.20.1.1:53: NOERROR in 7.154 ms, used by the node
    registry.k8s.io.	30	AAAA	2600:1901:0:bbc4::
```

The command asks for A and AAAA records by default and stops at the first server whose answer the node would use, marked "used by the node". `--all` asks every server, so you can compare their answers:

```console
$ talosctl -n 172.20.1.3 diag resolve --all --type A registry.k8s.io
registry.k8s.io A via 172.20.1.1:53: NOERROR in 3.114 ms, used by the node
    registry.k8s.io.	25	A	34.96.108.209
registry.k8s.io A via [2606:4700:4700::1111]:53: no response after 0.000 ms: dial udp [2606:4700:4700::1111]:53: connect: network is unreachable
registry.k8s.io A via [2001:4860:4860::8888]:53: no response after 0.000 ms: dial udp [2001:4860:4860::8888]:53: connect: network is unreachable
```

The second and third servers did not answer because the test node had only link-local IPv6 addresses and therefore no route to an IPv6 server. The node does not notice this while the first server answers, but it would lose name resolution if that server went down.

The DNS server of the test network answered a query for a name that does not exist with NOERROR and no records. The node accepts an empty answer, like an NXDOMAIN answer, and does not ask the next server:

```console
$ talosctl -n 172.20.1.3 diag resolve --type MX no-such-name.heimdallos.invalid
no-such-name.heimdallos.invalid MX via 172.20.1.1:53: NOERROR in 2.889 ms, used by the node
```

`--server` asks one given server instead of the node's servers, for example to check whether a public resolver knows a name that your own resolver does not.

![Listing the node's DNS servers and looking up registry.k8s.io through them](resolve.gif)

Recording: [resolve.cast](resolve.cast).

## Check an HTTPS endpoint

`diag http` connects to an endpoint and prints how long each step took: the name lookup, the TCP connect, the TLS handshake with the certificates the server sent, the time to the first byte of the response and the reading of the body. The certificates are verified against the root certificates of the node, so the check shows what the node itself trusts:

```console
$ talosctl -n 172.20.1.3 diag http https://registry.k8s.io/v2/
name lookup        5.787 ms  34.96.108.209
TCP connect        5.782 ms  34.96.108.209:443
TLS handshake     13.197 ms  TLS 1.3, TLS_AES_128_GCM_SHA256, ALPN http/1.1, certificate verified
  certificate  CN=registry.k8s.io, valid until 2027-02-07, names registry.k8s.io
  chain        CN=WR3,O=Google Trust Services,C=US, valid until 2029-02-20
  chain        CN=GTS Root R1,O=Google Trust Services LLC,C=US, valid until 2028-01-28
first byte        17.843 ms  401 Unauthorized
body               0.004 ms  24 bytes
total             43.802 ms  HTTP/1.1 401 Unauthorized
```

The registry answers an anonymous request to `/v2/` with 401 Unauthorized. The check still succeeds, because the server answered: an HTTP error status shows that the network path, the name and the certificate are fine.

The Kubernetes API server on the control plane node presents a certificate signed by the cluster's own certificate authority, which is not among the node's root certificates. The check fails at the TLS handshake and prints the certificate, so you can see who issued it and which names it covers:

```console
$ talosctl -n 172.20.1.3 diag http https://172.20.1.2:6443/version
TCP connect        3.197 ms  172.20.1.2:6443
TLS handshake     10.458 ms  FAILED: the certificate of 172.20.1.2 does not verify: x509: certificate signed by unknown authority
  certificate  CN=kube-apiserver,O=kube-master, valid until 2027-12-11, names e2e-qemu-controlplane-1 kubernetes kubernetes.default kubernetes.default.svc kubernetes.default.svc.cluster.local localhost 10.96.0.1 127.0.0.1 172.20.1.1 172.20.1.2
  chain        O=kubernetes, valid until 2036-12-08
total             15.960 ms  
the check failed at the TLS handshake: the certificate of 172.20.1.2 does not verify: x509: certificate signed by unknown authority
```

With `--insecure` the handshake completes and the request goes on, but the output still says why the certificate does not verify:

```console
$ talosctl -n 172.20.1.3 diag http --insecure https://172.20.1.2:6443/version
TCP connect        2.476 ms  172.20.1.2:6443
TLS handshake     11.324 ms  TLS 1.3, TLS_AES_128_GCM_SHA256, ALPN http/1.1, certificate NOT verified: verifying the certificate of 172.20.1.2: x509: certificate signed by unknown authority
  certificate  CN=kube-apiserver,O=kube-master, valid until 2027-12-11, names e2e-qemu-controlplane-1 kubernetes kubernetes.default kubernetes.default.svc kubernetes.default.svc.cluster.local localhost 10.96.0.1 127.0.0.1 172.20.1.1 172.20.1.2
  chain        O=kubernetes, valid until 2036-12-08
first byte         4.424 ms  401 Unauthorized
body               0.005 ms  129 bytes
total             21.460 ms  HTTP/1.1 401 Unauthorized
```

For a service that does not speak HTTP, `tcp://host:port` checks only the TCP connect and `tls://host:port` adds the TLS handshake. Here the worker checks that the etcd port of the control plane node accepts connections:

```console
$ talosctl -n 172.20.1.3 diag http tcp://172.20.1.2:2379
TCP connect        2.525 ms  172.20.1.2:2379
total              3.340 ms  
```

![Checking the registry, the Kubernetes API server with and without verification, and the etcd port](http.gif)

Recording: [http.cast](http.cast).

## Check the result

Each command prints its result as the last lines of its output: the packet loss of `ping`, the last hop of `traceroute`, the server marked "used by the node" for `resolve`, and the `total` line of `http`. When a check fails, such as a ping without replies or a TLS handshake that does not verify, `talosctl` prints the error after the output and exits with a non-zero status. You can therefore use the commands in a script that checks a node before an upgrade or after a change to the network configuration.

## Troubleshooting

**`rpc error: code = PermissionDenied desc = not authorized`.** The `talosconfig` has only the `os:reader` role, which may read the node's state but not send traffic from it. We created such a configuration with `talosctl config new --roles os:reader` and got this error. Use a configuration with the `os:operator` or `os:admin` role.

```console
$ talosctl -n 172.20.1.2 config new --roles os:reader /tmp/diag-demo/reader.talosconfig
$ talosctl --talosconfig /tmp/diag-demo/reader.talosconfig -e 172.20.1.2 -n 172.20.1.3 diag ping 172.20.1.2
rpc error: code = PermissionDenied desc = not authorized
```

![A client with the os:reader role is refused](rbac.gif)

Recording: [rbac.cast](rbac.cast).

**`talosctl` says that the node does not serve the diagnostics API.** The node runs Talos or a HeimdallOS build without the API. Upgrade the node, or run the check from another node that has it.

**`connect: network is unreachable` for some DNS servers.** The node has no route to these servers. In our run this happened to the IPv6 servers, because the node had no global IPv6 address. Either give the node an IPv6 route or remove the IPv6 servers from its configuration, so that it does not rely on servers it cannot reach.

**`x509: certificate signed by unknown authority` for a service inside the cluster.** Services such as the Kubernetes API server use certificates from the cluster's own certificate authority, which the node's root certificates do not include. Use `--insecure` to see the rest of the check; the output still shows the certificate and the reason it does not verify. If the server's certificate covers a name rather than the address you connect to, pass that name with `--server-name`.

**A hop in `traceroute` prints `* * *`.** The router at that hop did not answer the probes, which many routers do on purpose. If the hops after it answer, the path continues through it. If every hop after a certain point prints `*`, try `--icmp`, because some firewalls drop UDP probes and let ICMP echo requests through.

The full list of flags is in the [command-line reference](/docs/reference/cli/#talosctl-diag).

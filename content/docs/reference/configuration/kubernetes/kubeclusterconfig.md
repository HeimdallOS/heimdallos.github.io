---
title: KubeClusterConfig
description: "KubeClusterConfig configures Kubernetes cluster base settings."
generated_from: https://github.com/HeimdallOS/heimdall/blob/f3c63eb18a9c2b9c1db808cf3aaca1d932eb8113/website/content/v1.15/reference/configuration/kubernetes/kubeclusterconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: KubeClusterConfig
clusterName: example-cluster # The cluster name.
endpoint: https://example.com:6443/ # The Kubernetes API endpoint.
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`clusterName` |string |The cluster name.<br>It is used mostly for informational purposes, and gets included into kubeconfig.  | |
|`endpoint` |URL |The Kubernetes API endpoint.<br>For a single-node cluster, this can be the same as the node's IP address.<br>For a multi-node cluster, this should be the load balancer's IP address or DNS name,<br>or any other address (VIP, BGP, etc.) that can be used to reach the Kubernetes API server from the nodes.  | |

---
title: KubeCoreDNSConfig
description: "KubeCoreDNSConfig configures CoreDNS deployment."
generated_from: https://github.com/HeimdallOS/heimdall/blob/88d5286fce79057e164cd6cbed3a0cd65882a660/website/content/v1.15/reference/configuration/kubernetes/kubecorednsconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: KubeCoreDNSConfig
enabled: true # By default, CoreDNS deployment is enabled.
image: registry.k8s.io/coredns/coredns:v1.15.0 # The container image used to run the CoreDNS.
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`enabled` |bool |By default, CoreDNS deployment is enabled.<br>Set to false to disable the CoreDNS deployment.  | |
|`image` |string |The container image used to run the CoreDNS.<br><br>If the value is not set, the default image will be used.  | |

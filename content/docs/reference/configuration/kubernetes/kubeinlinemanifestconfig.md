---
title: KubeInlineManifestConfig
description: "KubeInlineManifestConfig configures a Kubernetes manifest to be applied to the cluster."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/kubernetes/kubeinlinemanifestconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: KubeInlineManifestConfig
name: namespace-ci # Name of manifest.
manifest: |- # Kubernetes manifest definition, it is supplied as a raw string.
    apiVersion: v1
    kind: Namespace
    metadata:
      name: ci
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Name of manifest.  | |
|`manifest` |string |Kubernetes manifest definition, it is supplied as a raw string.<br>It might contain a set of YAML documents separated by `---`.<br>The format matches what can be supplied as `kubectl apply -f <file>`.  | |

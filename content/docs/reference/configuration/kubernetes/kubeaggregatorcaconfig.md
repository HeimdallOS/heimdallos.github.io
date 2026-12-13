---
title: KubeAggregatorCAConfig
description: "KubeAggregatorCAConfig configures Kubernetes API aggregator accepted CAs."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/kubernetes/kubeaggregatorcaconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: KubeAggregatorCAConfig
# The currently active issuing certificate authority for the Kubernetes API aggregator flow.
issuingCA:
    cert: '--- EXAMPLE CERTIFICATE ---'
    key: '--- EXAMPLE KEY ---'
# The list of accepted CA certificates for the Kubernetes API server aggregator flow.
acceptedCAs:
    - '--- EXAMPLE AGGREGATOR CA ---'
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`issuingCA` |CertificateAndKey |The currently active issuing certificate authority for the Kubernetes API aggregator flow.<br><br>This field should only be set for the controlplane machines.<br>The value contains a private key and a certificate, PEM encoded.  | |
|`acceptedCAs` |[]string |The list of accepted CA certificates for the Kubernetes API server aggregator flow.<br><br>This field should only be set for the controlplane machines.<br>The value should be a PEM encoded certificate.<br>The issuing CA certificate is automatically added to the list of accepted CAs.  | |

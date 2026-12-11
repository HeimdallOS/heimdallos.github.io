---
title: KubeAPIServerCAConfig
description: "KubeAPIServerCAConfig configures Kubernetes API server CA."
generated_from: https://github.com/HeimdallOS/heimdall/blob/f3c63eb18a9c2b9c1db808cf3aaca1d932eb8113/website/content/v1.15/reference/configuration/kubernetes/kubeapiservercaconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: KubeAPIServerCAConfig
# The currently active issuing certificate authority for the Kubernetes API server.
issuingCA:
    cert: '--- EXAMPLE CERTIFICATE ---'
    key: '--- EXAMPLE KEY ---'
# The list of accepted CA certificates for the Kubernetes API server.
acceptedCAs:
    - '--- EXAMPLE CA ---'
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`issuingCA` |CertificateAndKey |The currently active issuing certificate authority for the Kubernetes API server.<br><br>This field should only be set for the controlplane machines.<br>The value contains a private key and a certificate, PEM encoded.  | |
|`acceptedCAs` |[]string |The list of accepted CA certificates for the Kubernetes API server.<br><br>The value should be a PEM encoded certificate.<br>The issuing CA certificate is automatically added to the list of accepted CAs.  | |

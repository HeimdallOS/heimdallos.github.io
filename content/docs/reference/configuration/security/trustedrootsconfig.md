---
title: TrustedRootsConfig
description: "TrustedRootsConfig allows to configure additional trusted CA roots."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/security/trustedrootsconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: TrustedRootsConfig
name: my-enterprise-ca # Name of the config document.
certificates: | # List of additional trusted certificate authorities (as PEM-encoded certificates).
    -----BEGIN CERTIFICATE-----
    ...
    -----END CERTIFICATE-----
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Name of the config document.  | |
|`certificates` |string |List of additional trusted certificate authorities (as PEM-encoded certificates).<br><br>Multiple certificates can be provided in a single config document, separated by newline characters.  | |

---
title: DiscoveryServiceConfig
description: "DiscoveryServiceConfig is a config document to configure a discovery service."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/cluster/discoveryserviceconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: DiscoveryServiceConfig
name: primary # Name of the discovery service configuration.
endpoint: https://discovery.talos.dev/ # Discovery service endpoint to use.
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Name of the discovery service configuration.  | |
|`endpoint` |URL |Discovery service endpoint to use. <details><summary>Show example(s)</summary>{{< highlight yaml >}}
endpoint: https://discovery.talos.dev/
{{< /highlight >}}</details> | |

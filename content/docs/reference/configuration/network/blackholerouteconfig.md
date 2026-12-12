---
title: BlackholeRouteConfig
description: "BlackholeRouteConfig is a config document to configure blackhole routes."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/network/blackholerouteconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: BlackholeRouteConfig
name: 10.0.0.0/12 # Route destination as an address prefix.
metric: 100 # The optional metric for the route.
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Route destination as an address prefix. <details><summary>Show example(s)</summary>{{< highlight yaml >}}
name: 10.0.0.0/12
{{< /highlight >}}</details> | |
|`metric` |uint32 |The optional metric for the route.  | |

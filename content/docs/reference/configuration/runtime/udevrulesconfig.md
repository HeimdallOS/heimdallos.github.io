---
title: UdevRulesConfig
description: "UdevRulesConfig is a udev rules config document."
generated_from: https://github.com/HeimdallOS/heimdall/blob/64c3739e30b4f8ecf811aee394343bbda5eea23a/website/content/v1.15/reference/configuration/runtime/udevrulesconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: UdevRulesConfig
# Custom udev rules.
rules:
    - SUBSYSTEM=="drm", KERNEL=="renderD*", GROUP="44", MODE="0660"
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`rules` |[]string |Custom udev rules.  | |

---
title: UdevRulesConfig
description: "UdevRulesConfig is a udev rules config document."
generated_from: https://github.com/HeimdallOS/heimdall/blob/f3c63eb18a9c2b9c1db808cf3aaca1d932eb8113/website/content/v1.15/reference/configuration/runtime/udevrulesconfig.md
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

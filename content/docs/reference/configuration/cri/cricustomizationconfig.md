---
title: CRICustomizationConfig
description: "CRICustomizationConfig configures the CRI containerd instance."
generated_from: https://github.com/HeimdallOS/heimdall/blob/f3c63eb18a9c2b9c1db808cf3aaca1d932eb8113/website/content/v1.15/reference/configuration/cri/cricustomizationconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: CRICustomizationConfig
name: enable-metrics # Name of the CRI customization.
content: | # CRI containerd configuration fragment in TOML format.
    [plugins."io.containerd.server.v1.metrics"]
      address = "0.0.0.0:11234"
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Name of the CRI customization.<br><br>Customizations are merged with physical CRI configuration parts in<br>lexicographical order by name. The legacy<br>`/etc/cri/conf.d/20-customization.part` machine file is included under<br>the reserved name `customization`.<br><br>Applying, updating, or removing a customization restarts CRI automatically.  | |
|`content` |string |CRI containerd configuration fragment in TOML format.  | |

---
title: SysfsConfig
description: "SysfsConfig configures Linux kernel sysfs values."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/runtime/sysfsconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: SysfsConfig
# Used to configure the machine's sysfs (kernel attributes under `/sys`).
params:
    devices.system.cpu.cpu0.cpufreq.scaling_governor: performance
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`params` |map[string]string |Used to configure the machine's sysfs (kernel attributes under `/sys`).<br>Values from this document are merged with the deprecated v1alpha1 machine.sysfs values (if set),<br>with this document taking precedence on key conflicts. <details><summary>Show example(s)</summary>SysfsConfig usage example.:{{< highlight yaml >}}
params:
    devices.system.cpu.cpu0.cpufreq.scaling_governor: performance
{{< /highlight >}}</details> | |

---
title: EtcFileConfig
description: "EtcFileConfig configures a user-managed file under /etc."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/runtime/etcfileconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: EtcFileConfig
name: nfsmount.conf # Path of the file relative to `/etc`.
mode: 0o644 # The file's permissions in octal.
contents: | # The contents of the file.
    [NFSMount_Global_Options]
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Path of the file relative to `/etc`.  | |
|`mode` |EtcFileMode |The file's permissions in octal.  | |
|`contents` |string |The contents of the file.  | |

---
title: ImageCacheConfig
description: "ImageCacheConfig configures Image Cache feature."
generated_from: https://github.com/HeimdallOS/heimdall/blob/88d5286fce79057e164cd6cbed3a0cd65882a660/website/content/v1.15/reference/configuration/cri/imagecacheconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: ImageCacheConfig
# Local (to the machine) image cache configuration.
local:
    enabled: true # Is the local image cache enabled.
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`local` |<a href="#ImageCacheConfig.local">LocalImageCacheConfig</a> |Local (to the machine) image cache configuration.  | |




## local {#ImageCacheConfig.local}

LocalImageCacheConfig configures local image cache.




| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`enabled` |bool |Is the local image cache enabled.  | |

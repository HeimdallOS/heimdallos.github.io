---
title: FilesystemScrubConfig
description: "FilesystemScrubConfig is a filesystem scrub configuration document. Filesystem scrub periodically checks mounted filesystems which support online scrubbing (currently XFS, via `xfs_scrub`) for metadata errors. Scrubbing is disabled by default; this document can adjust the default interval or enable scrubbing globally. Individual volumes can override the global settings via the `scrub` section of the volume configuration. Each volume is scrubbed at a stable, hash-derived time within the interval, which is different for each volume and each node, so that scrubs are spread out over time."
generated_from: https://github.com/HeimdallOS/heimdall/blob/f3c63eb18a9c2b9c1db808cf3aaca1d932eb8113/website/content/v1.15/reference/configuration/block/filesystemscrubconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: FilesystemScrubConfig
interval: 168h0m0s # The interval at which the filesystems are scrubbed.
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`interval` |Duration |The interval at which the filesystems are scrubbed.<br><br>Default value is 1 week, minimum value is 10 seconds.  | |

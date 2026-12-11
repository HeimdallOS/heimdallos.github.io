---
title: Machine configuration
description: Every document and field of the machine configuration, grouped by area.
weight: 30
---
A node is configured by one YAML file, the machine configuration. The file holds one or more documents separated by `---` lines. The `v1alpha1` document carries most of the settings, and every other document has the same three header fields:

```yaml
apiVersion: v1alpha1 # version of the document format
kind: LinkConfig      # type of the document
name: enp0s2          # present only in documents that can appear more than once
```

The pages below describe each document type, grouped by the Go package that defines it.

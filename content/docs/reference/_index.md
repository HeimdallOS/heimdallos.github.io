---
title: Reference
description: The talosctl commands, the node API and the machine configuration, generated from the source code.
kind: section
weight: 80
---
The reference describes the interfaces of HeimdallOS exactly as the code defines them. It is generated from the source code of [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) by `make docs`: the command reference from the `talosctl` commands, the API reference from the protobuf definitions, and the configuration reference from the comments on the Go types. The site copies it with `scripts/import-reference.py`, and each page links to the commit it was taken from.

HeimdallOS inherited this code from Talos Linux, so the generated text is licensed under MPL-2.0 and still says "Talos" where the code does. The names will change in the code first, and the reference will follow.

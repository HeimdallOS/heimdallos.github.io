---
title: HeimdallOS documentation
description: Tutorials, how-to guides, reference and explanations for HeimdallOS, a community-governed fork of Talos Linux.
list_children: false
---
HeimdallOS is an immutable operating system for Kubernetes nodes, managed through an API instead of a shell. It is a fork of Talos Linux and keeps its API and machine configuration format, so `talosctl` and existing configurations work with both systems.

The documentation has four parts, and each one answers a different question. If you have never run HeimdallOS or Talos, start with a tutorial.

[Tutorials](/docs/tutorials/) walk you through a complete task from an empty machine to a working result, such as your first cluster. Every command in them was run on a real machine, and the recordings show what you should see.

[How-to guides](/docs/how-to/) are recipes for a single job when you already know the system, such as moving a Talos cluster to HeimdallOS.

[Reference](/docs/reference/) describes every `talosctl` command, every API call and every machine configuration field. It is generated from the source code, so it matches the code at the commit it was taken from.

[Explanation](/docs/explanation/) covers why HeimdallOS exists, what it changes compared with Talos, and how its parts fit together.

Test results for each version are published on the [test reports](/reports/) page. If something in these pages is wrong or missing, [open an issue](https://github.com/HeimdallOS/heimdall/issues) or edit the page on GitHub with the link at the bottom.

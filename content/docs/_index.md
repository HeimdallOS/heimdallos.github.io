---
title: HeimdallOS documentation
description: Install, configure and run HeimdallOS, a community-governed fork of Talos Linux, with guides recorded on real machines and a reference generated from the code.
---
HeimdallOS is an immutable operating system for Kubernetes nodes, managed through an API instead of a shell. It is a fork of Talos Linux and keeps its API and machine configuration format, so `talosctl` and existing configurations work with both systems. If you have never run HeimdallOS or Talos, start with [Getting started](/docs/getting-started/); if you run Talos today, go to [Migrate](/docs/migrate/).

The sections below follow the life of a cluster, from the first installation to daily operation. Each page is also one of four kinds. A tutorial takes you through a whole task on a fresh machine, and every command in it was run for the recording on the page; the [list of tutorials](/docs/tutorials/) collects them. A [how-to guide](/docs/how-to/) solves one job for someone who already runs the system. The reference is generated from the source code, and the explanations describe how the system works and why.

Test results for each version are published on the [test reports](/reports/) page. If something on these pages is wrong or missing, [open an issue](https://github.com/HeimdallOS/heimdall/issues) or edit the page on GitHub with the link at the bottom.

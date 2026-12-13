---
title: Configure
description: Write and change the machine configuration of HeimdallOS nodes, from networking and disks to registries, certificates and system extensions.
kind: section
weight: 30
---
Everything a HeimdallOS node does is described in its machine configuration, a YAML document that you apply through the API. The guides in this section start with how the configuration is structured and how to change a running node with a patch, and then go through the settings that people change most often: network interfaces and virtual IPs, KubeSpan and WireGuard, disks and volumes, container registries and mirrors, time, certificates, system extensions and kernel arguments. The full list of fields is in the [configuration reference](/docs/reference/configuration/).

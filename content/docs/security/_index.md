---
title: Security
description: Harden HeimdallOS nodes, use Secure Boot and disk encryption, restrict access to the node API, and verify signatures and software bills of materials.
kind: section
weight: 50
---
HeimdallOS starts from a small attack surface: the root file system is read-only, there is no shell or SSH daemon, and every change goes through an authenticated API. This section explains how to tighten it further with Secure Boot and disk encryption bound to a TPM, how to give people and tools only the node API access they need, how HeimdallOS compares with the CIS benchmark, and how to verify the signatures, SBOMs and VEX documents published with each release. To report a vulnerability, follow the [security policy](https://github.com/HeimdallOS/heimdall/blob/main/SECURITY.md).

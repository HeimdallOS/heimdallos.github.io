---
title: Migrate
description: Move an existing cluster to HeimdallOS, starting with Talos Linux, node by node and with workloads running.
kind: section
weight: 60
---
HeimdallOS keeps the Talos API and machine configuration format, so a Talos cluster moves to HeimdallOS with an ordinary operating system upgrade, one node at a time, and can move back the same way. The guides in this section describe that path and what to change around it, such as the discovery service. Guides for clusters built with kubeadm or k3s will follow.

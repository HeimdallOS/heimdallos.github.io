---
title: Compliance evidence and gaps
description: Map HeimdallOS configuration checks to security control topics and see what remains untested.
weight: 35
section: security
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS publishes configuration and Kubernetes test evidence so that operators can assess the parts relevant to their systems. The mapping below identifies limited technical evidence. It does not establish that a product, deployment or organization meets a law or standard.

The checks run against a disposable QEMU cluster. Results apply to its recorded image digest, Kubernetes version and configuration. Start with the [latest compliance report](/reports/compliance-latest/), then check its version and the individual suite status. A failed or cancelled preparation run supplies no evidence that a security control works.

## Mapping

These are engineering mappings to control topics, not a clause-by-clause assessment. Each link leads to actual results; an empty count or `not-run` is a gap.

| Framework | Topic relevant to HeimdallOS | Function and check | Latest evidence | Gaps |
|---|---|---|---|---|
| CRA | Secure configuration of a product | Kubernetes admission defaults; PSS probes and configuration findings from kube-bench/Kubescape | [Results](/reports/compliance-latest/) | Product risk assessment, vulnerability handling, support commitments and reporting obligations are outside these checks. |
| DORA | ICT protection and testing | Reproducible cluster configuration scans; Kubernetes behavior tests | [Results](/reports/compliance-latest/) | Financial entity governance, recovery exercises, third-party arrangements and incident reporting are not assessed. |
| PCI DSS 4.0 | Secure system configuration | kube-bench and Kubescape inspect the test cluster; PSS probes exercise workload admission | [Results](/reports/compliance-latest/) | No cardholder-data environment is defined or tested. Network segmentation, application controls and operational procedures remain gaps. |
| NIS2 | System security and access control | Admission policy and cluster configuration checks | [Results](/reports/compliance-latest/) | Entity-specific risk management, incident handling, organizational access controls and physical controls are not assessed. |
| ISO 27001 Annex A | Configuration and technical access control evidence | Recorded benchmark findings and admission probes | [Results](/reports/compliance-latest/) | No Statement of Applicability, control ownership, management system or operating-effectiveness review is supplied. |
| SOC 2 | Security controls relevant to the described system | Versioned configuration findings and admission test results | [Results](/reports/compliance-latest/) | No service-system description, examination or evidence over an operating period is supplied. |
| BSI C5 | Security configuration of cloud infrastructure | Kubernetes configuration scans and admission checks | [Results](/reports/compliance-latest/) | Provider processes, customer responsibilities, physical facilities and an assurance engagement remain outside scope. |

The topics above are informed by the primary sources: [CRA Annex I](https://eur-lex.europa.eu/eli/reg/2024/2847/oj), [DORA](https://eur-lex.europa.eu/eli/reg/2022/2554/oj), [PCI DSS 4.0 SAQ C](https://www.pcisecuritystandards.org/documents/PCI-DSS-v4-0-SAQ-C.pdf), [ENISA NIS2 guidance](https://www.enisa.europa.eu/publications/nis2-technical-implementation-guidance), [ISO 27001](https://www.iso.org/standard/27001), [AICPA SOC 2 description criteria](https://www.aicpa-cima.com/resources/download/get-description-criteria-for-your-organizations-soc-2-r-report) and the [BSI C5 catalogue](https://www.bsi.bund.de/SharedDocs/Downloads/EN/BSI/Publications/CloudComputing/ComplianceControlsCatalogue-Cloud_Computing-C5.pdf?__blob=publicationFile&v=3). The table is our interpretation of where the recorded checks may contribute evidence.

## Reading findings

A Kubernetes conformance result concerns Kubernetes behavior. It is not a security benchmark score. Quick mode only checks that the test harness can run; it cannot replace the full suite.

CIS results retain raw pass, fail and warning counts. A file-path mismatch is still a finding until someone verifies the effective configuration. The versioned `tests/compliance/cis-exceptions.yaml` annotates the absent kubeadm service drop-in for check 4.1.1. The raw failure remains visible; equivalent service controls still need review. Warnings require review and appear in the report's skipped column.

Kubescape counts controls separately for NSA/CISA, MITRE ATT&CK and CIS. Some controls need host sensor data or manual review; skipped controls do not provide positive evidence. The inspected Kubescape 4.0.21 framework catalogue has no DISA STIG policy. DISA STIG is not covered: no reviewed policy source is available. No rules are invented, and CIS results do not substitute for DISA STIG.

FIPS 140-3 userspace verification is also a gap. The [design note](https://github.com/HeimdallOS/heimdall/blob/ci/compliance/docs/design/fips-userspace.md) describes the optional build and per-service runtime work still required. An ordinary release is not described as FIPS-enabled.

## Frequently asked questions

### Does a green workflow mean every benchmark passed?

No. The workflow requires usable evidence and passing conformance and admission checks. Benchmark findings remain visible as failed suites even when evidence collection succeeds. Read each suite and its notes.

### Can I use the report for my production cluster?

Use it as evidence about the recorded test image and configuration. Your workload, network, identities and operational procedures need their own assessment. A change in configuration can change the findings.

### Why can the latest report have no test counts?

Preparation may have failed, a run may have been cancelled, or an artifact may be unavailable. The report preserves those limits. It does not infer a successful test from a green job without a summary artifact.

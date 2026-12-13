---
title: Image signatures, SBOMs and vulnerability evidence
description: Understand platform-specific SBOM attestations and the unresolved kernel-version findings from the release image scans.
weight: 55
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

An image signature identifies its publisher, while an SBOM lists the components a cataloger found. A vulnerability scan adds database-dependent findings. HeimdallOS keeps these results separate because a valid signature does not establish that an image is free of vulnerabilities.

## Evidence for each platform

The shared `HeimdallOS/.github/actions/image-evidence` action accepts an image by digest. It signs the image index and each platform manifest, generates SPDX and CycloneDX JSON for each platform, attests both documents to that platform digest, and verifies the signatures and attestations against the calling workflow identity. `platforms.tsv` maps digests and platforms to filenames. Publishers must attach those files to their release or retain them as CI artifacts.

The [recorded probe](https://github.com/HeimdallOS/.github/actions/runs/49061460290) passed for `linux/amd64` and `linux/arm64/v8`, including both SBOM attestation types. It used a temporary package, not a HeimdallOS release image. The package is removed after the evidence is collected.

![Image and SBOM verification on two platforms](signatures.gif)

[Terminal recording](signatures.cast). The action requires an amd64 Linux runner with jq, registry authentication, and job permissions for `packages: write` and `id-token: write`. Its tools are downloaded at fixed versions and checked against pinned SHA-256 hashes. `sign: 'false'` collects SBOMs without signing or registry writes; it must not be presented as signature evidence.

## What the current release scans found

In the Rivendell `dev` pod, Syft 1.57.2 generated both formats from the three published v1.15.0-heimdall.1 images:

| Image | Platform | Cataloged packages |
| --- | --- | ---: |
| installer | linux/amd64 | 132 |
| installer-base | linux/amd64 | 132 |
| imager | linux/amd64 | 135 |

These image inventories supplement the release's existing build-generated SPDX document, which lists 497 packages. They cover different inputs, so the smaller counts do not justify removing the build-generated document.

Grype 0.122.1 and Trivy 0.77.0 scanned the documents with a fixable HIGH/CRITICAL threshold. The build-generated SPDX and both installer image inventories passed that threshold in both scanners. Grype reported **3 critical and 66 high findings in imager**; Trivy reported none at that threshold.

All 69 Grype entries identify `linux-kernel 7.3.8-talos`, and all their fix lists include `7.3.8`. The signed build-generated SPDX identifies the kernel as `7.3.8`. This suggests a version-suffix matching problem, but it is not a reviewed determination that the CVEs do not affect the image. The maintained VEX file therefore starts with `under_investigation` and grants no exemption.

[Scanner recording](scan.cast) and [raw SBOMs, scanner output and VEX](scanner-evidence.tar.gz) preserve the inputs and results. This is evidence from the published release and a pod run; it is not a claim that the original release pipeline ran this gate.

## Publication gate and VEX rules

The release gate runs both scanners on every SPDX input even after one scan fails. A fixable high or critical finding not suppressed by an applicable VEX statement stops publication. A scanner error also stops publication. Scan evidence is retained as an Actions artifact when the release is blocked.

Maintained assessments live in `security/vex/assessments.json`. Each assessment names an exact product digest. A `not_affected` exception needs a justification and an impact statement linking to evidence; the generator rejects tag-wide exceptions and incomplete justifications. The release document preserves those product identifiers. An assessment of an older digest cannot silently exempt a new image.

The [gate changes](https://github.com/HeimdallOS/heimdall/pull/114) are still under review. Until they merge and pass a candidate run, these scan results must not be described as an enforced production release gate.

## Limits

This evidence does not establish SLSA Build Level 3, coverage of every published kubelet or extension image, or reproducibility across builders. Those need separate runs and records. The previous release's verification instructions remain in the release-artifact guide.

## Frequently asked questions

### Can the kernel findings be ignored because another scanner passed?

No. The discrepancy needs investigation. Keep the gate blocked until the image is fixed or a supported, digest-specific assessment is reviewed.

### Does an SPDX attestation prove the inventory is complete?

No. It proves who attested that document for that digest. Cataloger coverage and the relationship between image and build inventories still need review.

---
title: Image signatures, SBOMs and vulnerability evidence
description: Understand platform-specific SBOM attestations and the reviewed kernel-version findings from the release image scans.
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

The initial 69 Grype entries identify `linux-kernel 7.3.8-talos`, and all their fix lists include `7.3.8`. The signed build-generated SPDX identifies the kernel as `7.3.8`. The follow-up review confirmed a version-suffix false positive for these 69 entries:

- Each Linux CNA record explicitly marks 7.3.8 unaffected. The [review inventory](kernel-review.json) retains all 69 source URLs and content hashes.
- The [pinned package recipe](https://github.com/siderolabs/pkgs/blob/9465f9927445b6f8cac0ecad04d50d518350eacf/Pkgfile#L114) selects Linux 7.3.8; its configuration appends `-talos` through `CONFIG_LOCALVERSION`. The eight downstream patches do not touch the program files listed in those CNA records.
- With the same Grype database, a diagnostic copy that changes only the kernel version and identifiers from `7.3.8-talos` to `7.3.8` has no remaining matches. The original inventory stays unchanged.
- Applied to the unchanged inventory, digest-scoped OpenVEX removes all 3 critical and 66 high findings. A control assessment naming a different image digest leaves the gate blocked.

[Suffix comparison recording](suffix-probe.cast), [VEX and wrong-digest control recording](vex-live.cast), and [raw reviewed evidence](reviewed-kernel-evidence.tar.gz) preserve the results. Other unknown-severity matches remain visible; this is a HIGH/CRITICAL gate, not a declaration that the image has no vulnerabilities.

Grype needs the native Syft JSON to retain the image's OCI identity. Converting through SPDX loses `repoDigests`, so an image-scoped VEX document cannot match it. The shared action now retains Syft JSON alongside the published SPDX and CycloneDX formats. Trivy continues to consume SPDX.

[Scanner recording](scan.cast) and [raw SBOMs, scanner output and VEX](scanner-evidence.tar.gz) preserve the inputs and results. This is evidence from the published release and a pod run; it is not a claim that the original release pipeline ran this gate.

## Publication gate and VEX rules

The release gate runs both scanners on every SPDX input even after one scan fails. A fixable high or critical finding not suppressed by an applicable VEX statement stops publication. A scanner error also stops publication. Scan evidence is retained as an Actions artifact when the release is blocked.

Maintained assessments live in `security/vex/assessments.json`. Each assessment names an exact product digest and the affected component PURL. A `not_affected` exception needs a justification and an impact statement linking to evidence; the generator rejects tag-wide exceptions and incomplete justifications. The release document preserves those product identifiers. A new imager digest receives these kernel assessments only if both embedded kernel files have exactly the reviewed SHA-256 hashes. The generated kernel inventory is retained with the release. Changed or missing kernel bytes receive no inherited exemption.

The [gate changes](https://github.com/HeimdallOS/heimdall/pull/114) are still under review. Until they merge and pass a candidate run, these scan results must not be described as an enforced production release gate.

## Why the first release dry-run failed to build an ISO

The first dry-run embedded `v0.0.0-test.2026121301` as the OS version. The imager interprets versions below 1.10 as the legacy GRUB boot layout. That path auto-detects all GRUB platforms and requests `/usr/share/grub/unicode.pf2`, which the image does not contain.

The planned `v1.15.0-heimdall.2` selects the modern boot layout. On the same published imager, GRUB auto-detection reproduced the font error, while the explicit current BIOS platform produced an ISO. [Recorded GRUB comparison](font-probe.cast). This is a boot-tool diagnostic, not a boot of the planned release.

![Legacy GRUB failure and current-platform success](font-probe.gif)

The dry-run correction keeps the `v0.0.0-test.N` publication namespace but builds the OS as `v1.15.0-test.N`, derived from the source release line. It remains under review in [release verification PR 101](https://github.com/HeimdallOS/heimdall/pull/101); a complete candidate run is still required.

## Limits

This evidence does not establish SLSA Build Level 3, coverage of every published kubelet or extension image, or reproducibility across builders. Those need separate runs and records. The previous release's verification instructions remain in the release-artifact guide.

## Frequently asked questions

### Can the kernel findings be ignored because another scanner passed?

No. These assessments rely on Linux CNA records, the pinned build recipe, unchanged kernel bytes and controlled scanner comparisons. A different scanner passing alone is insufficient.

### Does an SPDX attestation prove the inventory is complete?

No. It proves who attested that document for that digest. Cataloger coverage and the relationship between image and build inventories still need review.

---
title: Image signatures, SBOMs and vulnerability evidence
description: Understand the SBOMs, scanner reports and OpenVEX document that ship with every HeimdallOS release, verify the VEX attestation with cosign, and see why the reviewed kernel findings do not block a release.
weight: 55
verified: v0.0.0-test.2026121601, 2026-12-16
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

Every HeimdallOS release ships an SPDX, CycloneDX and Syft software bill of materials (SBOM) for each image and platform, the Trivy and Grype reports the release was checked with, and `release.openvex.json`, an OpenVEX document. VEX, short for Vulnerability Exploitability eXchange, records which reported vulnerabilities the maintainers assessed as not affecting an exact image, and why. The release workflow attaches that document to every image as a signed attestation, so you can check it with cosign before you trust a scan result.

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

The release workflow runs this gate before it sets any release tag. The [dry run of 16 December](https://github.com/HeimdallOS/heimdall/actions/runs/49808292451) built candidate `v0.0.0-test.2026121601`, passed the QEMU integration tests and ran both scanners on the build SBOM and on the three image SBOMs. Its imager has a new digest, but both kernel binaries in it match the reviewed hashes, so the release document carries the 69 kernel assessments for the new digest as well as the reviewed one. Grype ignored exactly those 69 kernel matches as `not_affected` and found no other fixable high or critical vulnerability; Trivy found none in any input. The dry run set no release tags and created no GitHub release.

## Check the VEX of a release

Download `release.openvex.json` from the release files, or read it from any release image. The second way also proves that the release workflow of `HeimdallOS/heimdall` signed the document. The commands need cosign 3; cosign 2.4 reports `no matching attestations` for the same image, because it does not read the bundle format that the release workflow writes.

```console
$ IMAGER=ghcr.io/heimdallos/imager@sha256:93f3194aa65697823692851d5b301f071196d0cad2cb91a7b934ae4617bd9021
$ cosign verify-attestation $IMAGER --type https://openvex.dev/ns/v0.2.0 \
    --certificate-identity-regexp '^https://github.com/HeimdallOS/heimdall/\.github/workflows/heimdall-release\.yaml@' \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  | jq -r .payload | base64 -d | jq '.predicate | {id: .["@id"], statements: (.statements | length)}'
Verification for ghcr.io/heimdallos/imager@sha256:93f3194aa65697823692851d5b301f071196d0cad2cb91a7b934ae4617bd9021 --
The following checks were performed on each of these signatures:
  - The cosign claims were validated
  - Existence of the claims in the transparency log was verified offline
  - The code-signing certificate was verified using trusted certificate authority certificates
{
  "id": "https://github.com/HeimdallOS/heimdall/releases/tag/v0.0.0-test.2026121601#openvex",
  "statements": 69
}
$ jq -r '[.statements[].products[]["@id"]] | group_by(.) | map("\(length) statements: \(.[0])")[]' release.openvex.json
69 statements: pkg:oci/imager@sha256:93f3194aa65697823692851d5b301f071196d0cad2cb91a7b934ae4617bd9021?repository_url=ghcr.io%2Fheimdallos%2Fimager
69 statements: pkg:oci/imager@sha256:9bd2dc37b0adfc2a3312b13a76d182b24f669b40485468b41187388f2cda9433?repository_url=ghcr.io%2Fheimdallos%2Fimager
$ jq '[.ignoredMatches[] | select(.appliedIgnoreRules[]?["vex-status"] == "not_affected")] | length' imager-*.grype.json
69
```

For a published release, replace the digest with the imager line from `images.txt` and the `@id` shows the release tag. Every statement names an exact image digest, so a statement cannot cover an image that was not reviewed. The [terminal recording](vex-release.cast) shows the same commands on the dry-run candidate, including a check that the attested document and the file are identical. Dry-run candidates are temporary and are removed from the registry after the check, so repeat it with the digest of a published release.

![Verifying the VEX attestation of the dry-run candidate](vex-release.gif)

## Why the first release dry-run failed to build an ISO

The first dry-run embedded `v0.0.0-test.2026121301` as the OS version. The imager interprets versions below 1.10 as the legacy GRUB boot layout. That path auto-detects all GRUB platforms and requests `/usr/share/grub/unicode.pf2`, which the image does not contain.

The planned `v1.15.0-heimdall.2` selects the modern boot layout. On the same published imager, GRUB auto-detection reproduced the font error, while the explicit current BIOS platform produced an ISO. [Recorded GRUB comparison](font-probe.cast). This is a boot-tool diagnostic, not a boot of the planned release.

![Legacy GRUB failure and current-platform success](font-probe.gif)

The dry-run correction keeps the `v0.0.0-test.N` publication namespace but builds the OS as `v1.15.0-test.N`, derived from the source release line. The [dry run of 16 December](https://github.com/HeimdallOS/heimdall/actions/runs/49808292451) used this correction: it built `v1.15.0-test.2026121601` and produced the ISO and disk image.

## Limits

This evidence does not establish SLSA Build Level 3, coverage of every published kubelet or extension image, or reproducibility across builders. Those need separate runs and records. The previous release's verification instructions remain in the release-artifact guide.

## Frequently asked questions

### Can the kernel findings be ignored because another scanner passed?

No. These assessments rely on Linux CNA records, the pinned build recipe, unchanged kernel bytes and controlled scanner comparisons. A different scanner passing alone is insufficient.

### Does an SPDX attestation prove the inventory is complete?

No. It proves who attested that document for that digest. Cataloger coverage and the relationship between image and build inventories still need review.

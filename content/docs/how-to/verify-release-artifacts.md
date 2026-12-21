---
title: Verify release artifacts
description: Check HeimdallOS release file checksums, Sigstore signatures and the installer SPDX attestation before installing.
weight: 18
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

Verify the downloaded release files and container images against the release workflow's identity before installing HeimdallOS. The check rejects a changed file or a signature from a different workflow or tag.

## Prerequisites

Use a Linux machine with Bash, GNU coreutils, curl and cosign v3.1.6. Download all assets from the [v1.15.0-heimdall.1 release](https://github.com/HeimdallOS/heimdall/releases/tag/v1.15.0-heimdall.1) into one directory. Keep each `.bundle` file next to the file it signs. Image verification needs access to `ghcr.io`.

Obtain `hack/heimdall/verify-release.sh` from the [HeimdallOS source repository](https://github.com/HeimdallOS/heimdall). Run the script from that checkout, with the path to your downloaded assets as its first argument.

## Verify the release

The certificate identity must name the repository, workflow and release tag you expect. Do not copy an identity from an untrusted signature to make verification pass.

```sh
bash hack/heimdall/verify-release.sh /path/to/release-files \
  https://github.com/HeimdallOS/heimdall/.github/workflows/heimdall-release.yaml@refs/tags/v1.15.0-heimdall.1
```

The script verifies the two signed checksum manifests, checks the files against both manifests, verifies each file's bundle, then verifies each image by digest and the installer's SPDX attestation. The recorded run ended with:

```text
Release signatures, installer SPDX attestation and checksums verified.
```

![Release signature verification](verify.gif)

[Download the terminal recording](verify.cast). The recording was made in the `dev` pod on Rivendell on 13 December 2026 against the published release. Changing `images.txt` or using the wrong certificate identity caused the check to fail in separate negative tests.

The release workflow runs the same check before uploading the release assets. A failed check stops release creation. Images are uploaded under candidate tags first. Release tags are assigned only after verification succeeds. Candidate bytes remain accessible in the registry; verification does not make them private. A manual `dry-run=true` build requires a `v0.0.0-test.N` publication version and skips release-tag promotion and GitHub release creation. The embedded OS version keeps the source release line (for example, `v1.15.0-test.N`), because the imager uses that version to select its boot path. The [live diagnosis](/docs/explanation/image-evidence/#why-the-first-release-dry-run-failed-to-build-an-iso) explains the failed older trial.

To repeat the published-release check in CI, dispatch `heimdall-release-verification.yaml` with `version=v1.15.0-heimdall.1`. The [manual run](https://github.com/HeimdallOS/heimdall/actions/runs/49058632284) passed on 13 December 2026. Its `release-verification` artifact contains the verification log.

## What this release proves

The release contains signatures for installer, installer-base and imager, plus signed files and one SPDX SBOM for the amd64 installer. Successful verification establishes the signing workflow and checks artifact integrity. It does not establish that the software has no vulnerabilities.

This release does not provide CycloneDX SBOMs for every image and platform, OpenVEX, or SLSA build provenance. A successful signature check must not be reported as SLSA Build Level 3 or as a passing CVE gate.

## Undo

Verification changes no cluster or registry state. Remove the directory of downloaded assets when you no longer need it.

## Troubleshooting

- **Certificate identity mismatch:** check the exact tag and workflow path. A manually dispatched build has a branch identity rather than a tag identity.
- **Checksum mismatch:** download the affected file again from the same release. Stop if the mismatch remains.
- **Missing bundle or SBOM attestation:** check that you downloaded every asset and selected the release covered by this page. Do not bypass the missing check.
- **Registry or network failure:** restore access and rerun verification. An incomplete check is not a successful check.

## Frequently asked questions

### Can I verify only the checksum?

A checksum detects changes relative to the manifest. Verify the manifest's signature too, so a replacement manifest cannot silently change the expected checksum.

### Does this verify kubelet and extension images?

No. This release's signed `images.txt` lists installer, installer-base and imager. Separate publishing workflows need their own verification evidence.

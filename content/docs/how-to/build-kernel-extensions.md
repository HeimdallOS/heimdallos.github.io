---
title: Build a module extension for the kernel candidate
description: Build an out-of-tree module with the candidate kernel build tree and understand its signing and loading requirements.
weight: 75
verified: "v1.15.0-kernel.49076497653, 2026-12-13"
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

A module extension must use the exact kernel build tree and a signing identity that kernel trusts. The candidate template builds v4l2loopback v0.15.4, strips its debugging information, signs the module, checks the appended signature and packages a system extension. The recorded arm64 candidate compiled and passed module-loading checks in a minimal QEMU guest. The matching generic arm64 image also enabled the extension and reached the maintenance API certificate stage. Physical-board acceptance remains separate; this is not a production installation recommendation.

## Prerequisites

Use the kernel candidate source and its pinned input revisions. The example is GPL-2.0; retain its COPYING file and corresponding source. The kernel recipe is MPL-2.0 and the kernel is GPL-2.0. The HeimdallOS template is Apache-2.0; it does not relicense these inputs.

For a persistent identity, a maintainer must enroll the public certificate and provision the matching private bundle in the protected signing environment. A public certificate cannot sign modules. With no secret, the kernel and extension from one workflow run share an ephemeral key. An extension from another run will not share that identity.

## Build and inspect

The `kernel-candidate` workflow builds one native architecture per manual run. It builds the kernel twice with the same key, compares installed file contents, then builds the extension against that build tree. The kernel, SDK and extension are published only when publication is selected and all preceding steps pass.

To start a reviewed candidate build, select its source ref and one architecture:

```bash
gh workflow run heimdall-kernel.yaml -R HeimdallOS/heimdall \
  --ref "$REVIEWED_REF" -f architecture=arm64 -f publish=true
```

Use `amd64` for a separate native run. Keep only one kernel or board run active at a time. Inspect the completed job and retain its `kernel-<architecture>-<run-id>` evidence artifact before using any package reference. A failed or cancelled run is not a published candidate.

The template lives under `kernel/extensions/v4l2loopback/`. Its compilation stage has no signing secret. A clean SDK stage receives only the compiled module and licence file; it checks the module format before mounting the key for signing. Review all source and build steps before granting access to a persistent identity.

Use the resulting `kernel.release`, configuration, `Module.symvers`, certificate fingerprint and immutable package references as one set. Never substitute an SDK merely because its numeric kernel version matches. Configuration and exported symbol versions are part of compatibility.

## Verify

The [recorded signing helper checks](/docs/explanation/our-kernel/) exercise ephemeral fallback, enrolled identities and rejection of invalid inputs. The module verifier checks the appended signature against the exact public certificate; its tests reject a different signer, modified bytes and missing or truncated signatures.

A separate `kernel-module-candidate` workflow can verify the published SDK and extension by immutable digest and boot a minimal QEMU guest without recompiling the kernel. It requires the signed module to load and unsigned and wrong-key copies to be rejected. The [recorded arm64 run](/reports/kernel-module-49074370136/) passed all three checks with kernel `7.3.8-heimdall` and QEMU 8.2.2. The earlier attempt timed out without serial output; the retry used the same packages with a revised console harness.

![Signed module loading and rejection checks](/docs/explanation/our-kernel/arm64-module-boot.gif)

Download the [terminal recording](/docs/explanation/our-kernel/arm64-module-boot.cast) and [guest serial log](/docs/explanation/our-kernel/arm64-module-boot.log). The test loads and unloads v4l2loopback; it does not test video streaming or a complete HeimdallOS installation. The final extension container removes incompatible packaging metadata; its signed module bytes were compared with the tested package and are unchanged. Use the matching [kernel, SDK and corrected extension references](/docs/explanation/our-kernel/arm64-references.txt).

## Undo

Keep candidate images and extensions separate from a production upgrade. The candidate workflow does not change the release default. Remove an unused candidate by its recorded package version after retaining its public evidence; do not remove another run's package or signing identity.

## Troubleshooting

- A certificate mismatch means the supplied private bundle does not match the reviewed certificate. Fix enrollment; do not disable the check.
- A module rejected by the kernel may have the wrong signing identity or incompatible symbol versions. Compare the full build evidence, not just the version string.
- Stripping or changing a module after signing invalidates its signature. Strip first, sign second.

## Frequently asked questions

### Can a third-party builder use the published certificate to sign?

No. Submit reviewed source for the protected signing workflow, or build a separate kernel and extensions using a key you control.

### Can I use yesterday's ephemeral SDK for today's kernel?

Do not assume compatibility. Each run creates a different signing identity. Use the kernel and extension artifacts produced together by the same run.

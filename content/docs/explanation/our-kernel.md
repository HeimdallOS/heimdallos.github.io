---
title: The HeimdallOS kernel candidate
description: Why HeimdallOS builds a kernel candidate, how module signing works, and which checks remain before it can become the default.
weight: 60
verified: "v1.15.0-kernel.49076497653, 2026-12-13"
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS needs its own kernel signing identity to build approved out-of-tree modules and support additional boards. The candidate builds the kernel from the pinned upstream package recipe and leaves userspace packages with `siderolabs/pkgs`. Released images still use the upstream kernel; the candidate has not passed the gates required to change that default.

## What changes

The recipe starts from `siderolabs/pkgs` v1.15.0, commit `9465f9927445b6f8cac0ecad04d50d518350eacf`, which selects Linux 7.3.8. Its source checksums, configuration and existing patches remain the starting point. The recipe stays under MPL-2.0; the kernel remains GPL-2.0. HeimdallOS build tooling uses Apache-2.0.

The candidate sets the kernel release suffix to `-heimdall`, disables automatic local-version suffixes, requires valid module signatures, and uses a key supplied through a BuildKit secret mount. Additional patches belong in an ordered series. It currently backports the upstream [objtool signal-stack sizing fix](https://git.kernel.org/tip/244c6190fc44547c5bd8e5a9d927aa354bbf8737), needed by the amd64 build host. This changes a build-time tool; the original arm64 candidate predates the backport. These changes let HeimdallOS approve its own modules without changing the userspace package base.

The existing `PKG_KERNEL` build variable selects the kernel package for installer and imager builds. A candidate is an explicit choice. Modules compiled for a different kernel build or signed by a different key must not be mixed into it.

## Two signatures with different jobs

The kernel checks the X.509 signature attached to each module. Cosign signs the container image digest and identifies the publishing workflow. A valid cosign signature cannot make a module load on a kernel that does not trust its module-signing certificate.

A persistent module key requires a maintainer to enroll a public certificate in the repository and provision the matching private bundle in a protected GitHub environment. The build rejects a mismatched certificate or an invalid secret. The private key must never be committed or published. The [maintainer procedure](https://github.com/HeimdallOS/heimdall/pull/117) also describes rotation and compromise handling.

Without that secret, the job generates an ephemeral key and says so in its summary. Both reproducibility builds and the example extension use that same key. Another run has another identity. Public certificates can verify signatures; they cannot sign new modules.

## What the recorded checks establish

The signing checks ran in the Rivendell development pod. They accepted a valid key/certificate pair and rejected an existing output directory, a mismatched pair, an unenrolled certificate, an RSA-2048 key outside the RSA-4096 policy, and an invalid PEM input. Five additional tests checked the appended signature container: the expected signer passed; a different certificate, modified bytes, unsigned input and a truncated signature failed as expected.

![Module signing checks](signing.gif)

[Terminal recording](signing.cast). These are build-tool and cryptographic checks. They do not establish that an extension loads on a running kernel.

The [first arm64 attempt](/reports/kernel-candidate-49062244355/) stopped at Buildx filesystem permissions. The [second attempt](/reports/kernel-candidate-49062747441/) found an incompatible Dockerfile frontend. A later attempt reached native compilation and was cancelled to correct a subsequent build command. Public reports retain these outcomes instead of treating them as successful kernel builds.

The [board-profile CI report](/reports/kernel-board-ci-49065957099/) records separate failures in existing Go tests whose expected error wording differs from implementation. Those are not kernel or board boot results.

## Recorded arm64 build

The [native arm64 run](/reports/kernel-candidate-49064209640/) built `7.3.8-heimdall` twice without reusing the first build's compilation cache. The installed files matched. The example module compiled, its appended signature verified, and the kernel, SDK and extension packages were published publicly with verified cosign signatures.

![Final kernel package export](arm64-build.gif)

This is the final 12 seconds of the first build, with its original output and timing. Download the [excerpt recording](arm64-build.cast) or the [complete recording, compressed](arm64-build-full.cast.gz).

The initial extension put its GPL notice in a path the system-extension validator does not allow. The [first correction](/reports/kernel-extension-layout-49072702678/) moved that notice but retained top-level metadata that the extension loader also rejects. The [final layout correction](/reports/kernel-extension-layout-49076387326/) keeps only `manifest.yaml` and `rootfs` at the top level, places the notice under `/usr/local/share/licenses`, preserves the signed module bytes, verifies the module signature and signs the corrected container. Public certificates remain in build evidence and the kernel package. Use the corrected extension in the [arm64 package references](arm64-references.txt); the [original references](arm64-original-references.txt) are retained as historical evidence, not installation instructions.

The [public module certificate](arm64-module-certificate.pem) has SHA-256 fingerprint:

```text
61e90eabe5a323da9c6bd6a392e6cc16af7b6fdc24f060d4c51cef8e3c26a31a
```

It belongs to this ephemeral arm64 build. It is not a persistent release identity and cannot sign another module.

## Native amd64 build

The [first amd64 attempt](/reports/kernel-candidate-49082883643/) failed in `objtool` before producing a kernel. Its musl build used a fixed signal-stack size smaller than the host required. The ordered patch series retains the upstream fix, author and GPL licence. A new native build must pass before an amd64 package or combined architecture index can be recommended.

## Verify the package publisher

For the recorded arm64 kernel, require the producer's exact workflow identity as well as the GitHub OIDC issuer:

```bash
KERNEL_REFERENCE=ghcr.io/heimdallos/kernel@sha256:76a2d0e9345da62d9cdc6322590facfda1a3ada0edf74c49b4672d5030f4f806
cosign verify "$KERNEL_REFERENCE" \
  --certificate-identity 'https://github.com/HeimdallOS/heimdall/.github/workflows/heimdall-kernel.yaml@refs/heads/feat/w3-kernel' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

That historical identity includes the candidate branch. Do not substitute `main` for a signature produced on another ref. A later combined architecture index has its own publishing workflow and signature; verify the identity recorded for that index. Package verification does not replace module-loading or hardware tests.

## Release gates

The arm64 native builds, file comparison and cryptographic checks have passed. The [minimal arm64 QEMU guest](/reports/kernel-module-49074370136/) also loaded the signed module and rejected unsigned and wrong-key copies. The [generic arm64 image](/reports/kernel-board-49076497653/) also booted with the final extension enabled and reached the maintenance API certificate stage. Native amd64 and the combined architecture index still need their own results. Before it becomes the default, the QEMU integration suite, scenarios and the security stand must also pass on that exact kernel. Raspberry Pi hardware acceptance is separate: **needs: Raspberry Pi 5 boards**. A QEMU virt result cannot establish Pi firmware, Ethernet or storage compatibility.

## Frequently asked questions

### Does this replace every upstream package?

No. The kernel is the selected exception because HeimdallOS needs control of module signing and board support. The userspace packages stay upstream.

### Can I sign a module using the published certificate?

No. Signing needs the private key. An external builder submits reviewed source for the protected signing workflow, or builds a separate kernel with a key they control.

### Does an ephemeral candidate establish the release signing identity?

No. It is evidence for one test run. A maintainer must provision the persistent identity before the kernel can become a supported release default.

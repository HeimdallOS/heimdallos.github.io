---
title: The HeimdallOS kernel candidate
description: Why HeimdallOS builds a kernel candidate, how module signing works, and which checks remain before it can become the default.
weight: 60
verified: ""
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS needs its own kernel signing identity to build approved out-of-tree modules and support additional boards. The candidate builds the kernel from the pinned upstream package recipe and leaves userspace packages with `siderolabs/pkgs`. Released images still use the upstream kernel; the candidate has not passed the gates required to change that default.

## What changes

The recipe starts from `siderolabs/pkgs` v1.15.0, commit `9465f9927445b6f8cac0ecad04d50d518350eacf`, which selects Linux 7.3.8. Its source checksums, configuration and existing patches remain the starting point. The recipe stays under MPL-2.0; the kernel remains GPL-2.0. HeimdallOS build tooling uses Apache-2.0.

The candidate sets the kernel release suffix to `-heimdall`, disables automatic local-version suffixes, requires valid module signatures, and uses a key supplied through a BuildKit secret mount. Additional kernel patches belong in an ordered series; no additional Linux source patch has been added so far. These changes let HeimdallOS approve its own modules without changing the userspace package base.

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

## Release gates

The candidate needs successful native builds, a comparison of two clean builds, module loading and rejection checks, and a generic arm64 QEMU boot. Before it becomes the default, the QEMU integration suite, scenarios and the security stand must also pass on that exact kernel. Raspberry Pi hardware acceptance is separate: **needs: Raspberry Pi 5 boards**. A QEMU virt result cannot establish Pi firmware, Ethernet or storage compatibility.

## Frequently asked questions

### Does this replace every upstream package?

No. The kernel is the selected exception because HeimdallOS needs control of module signing and board support. The userspace packages stay upstream.

### Can I sign a module using the published certificate?

No. Signing needs the private key. An external builder submits reviewed source for the protected signing workflow, or builds a separate kernel with a key they control.

### Does an ephemeral candidate establish the release signing identity?

No. It is evidence for one test run. A maintainer must provision the persistent identity before the kernel can become a supported release default.

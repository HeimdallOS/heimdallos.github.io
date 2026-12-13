---
title: Test the Raspberry Pi 5 candidate
description: Prepare a Pi 5 or CM5 hardware acceptance run and distinguish generic arm64 checks from physical board support.
weight: 45
verified: source and profile review, 2026-12-13
status: draft
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

The Raspberry Pi 5 profile is an experimental arm64 image path for the HeimdallOS kernel candidate. Physical installation has not been verified: **needs: Raspberry Pi 5 boards**. CM5 needs its own hardware result. Do not treat a generic arm64 QEMU boot as proof that a Pi boots or that its Ethernet and storage work.

## Prerequisites

Use a dedicated Pi 5 or CM5 test board, suitable power supply, spare storage, serial or HDMI capture, and a network where a failed experiment will not affect an existing cluster. Record the board model and revision, memory, EEPROM version, storage model and power supply before the run.

The `raspberrypi-candidate` workflow needs a published HeimdallOS kernel package by immutable digest and its exact `kernel.release`. It builds a native arm64 imager, assembles the Pi profile and a separate generic virt profile, checks the Pi image structure, and boots only the generic image in QEMU. These are workflow capabilities; this draft awaits completed build evidence.

## Image contents and licences

The profile pins `siderolabs/sbc-raspberrypi` v0.3.0 by digest. Its MPL-2.0 installer supplies U-Boot and device trees. U-Boot is GPL-2.0; device trees retain the Linux source and per-file licence notices. The board supplies its EEPROM firmware; this profile does not bundle it. The operating-system kernel comes from the selected HeimdallOS package, while userspace packages stay upstream.

The [source inventory](https://github.com/HeimdallOS/heimdall/pull/119) records revisions, checksums, licences and the scope of each input. Pi 4 is excluded from this candidate because it needs a separate firmware profile and verification.

## Hardware procedure — not yet verified

1. Retain the candidate image checksum, kernel digest, exact kernel release, public signing certificate and any extension digest together. Verify the downloaded image checksum before writing it.
2. Write the raw image to spare storage using a tool that makes the destination device explicit. Writing an image destroys the existing contents of that device. Do not use a disk containing data you need.
3. Boot with serial or HDMI capture and retain the complete output. If the maintenance API becomes available, configure a dedicated test cluster using the normal machine-configuration procedure. Keep its client configuration private.
4. From the reviewed source checkout, run the hardware evidence script with the real node address, local client configuration, expected kernel release and a new directory:

   ```bash
   hack/heimdall/kernel/rpi5-hardware-check.sh \
     "$NODE_IP" "$TALOSCONFIG" "$EXPECTED_KERNEL_RELEASE" "$NEW_EVIDENCE_DIRECTORY"
   ```

   This is the prescribed future hardware command, not a recorded successful run. It checks the board identity and exact running kernel, collects link, disk and boot information, and waits for cluster health.
5. Test ten cold boots and ten reboots, sustained Ethernet traffic, each intended SD/NVMe/USB device, and upgrade/rollback with a workload. Load the matching signed test extension and verify rejection of unsigned and wrong-key modules. Repeat separately on CM5.

## Verify and retain evidence

Acceptance requires the expected kernel on the actual board, healthy cluster operation, working intended peripherals and the module-signing tests. Keep the raw logs and failures. A successful structure check establishes that expected boot files exist; it does not establish a firmware handoff. A successful generic virt boot establishes only that the operating system reaches the tested stage on that virtual machine.

## Undo

Shut down the test board and remove the spare test medium. Restore the previously working medium or image using its own documented recovery procedure. This profile does not update EEPROM firmware. Destroy the dedicated test cluster and its credentials only after preserving the evidence you need.

## Troubleshooting

- No early boot output: retain the board and EEPROM details and capture the bootloader output; do not infer a kernel failure from a blank screen alone.
- Wrong kernel release: compare the image, kernel digest and build artifacts before testing modules.
- Missing network or storage: retain device-tree identity, boot logs and detected devices. Do not mark hardware support complete based on the generic QEMU result.

## Frequently asked questions

### Is Pi 5 officially verified on hardware?

No. The candidate profile and automated checks are preparation for hardware acceptance. The physical gate remains open.

### Does a Pi 5 result cover CM5 or Pi 4?

No. CM5 needs a separate board result. Pi 4 is outside this candidate's firmware profile.

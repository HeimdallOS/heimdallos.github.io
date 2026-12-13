---
title: Supply-chain report collection
description: How release, signature, vulnerability and reproducibility runs reach the public reports site.
weight: 65
verified: v1.15.0-heimdall.1, 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

Supply-chain reports preserve what each workflow attempt actually ran, including failed preparation. The site importer reads completed release, release-verification, reproducible-build and Scorecard runs from HeimdallOS/heimdall and proposes a report pull request.

## Collection rules

The importer is scheduled hourly at minute 43 UTC and supports manual dispatch. It uses the site's GitHub token to read public run evidence and open a site pull request; no cross-repository secret is required. While scheduled triggers are unavailable, use manual dispatch and inspect its result.

```sh
gh workflow run import-supply-chain.yaml -R HeimdallOS/heimdallos.github.io -f run_id=49087745598
```

A report ID includes both the source run ID and attempt number. Pull-request checks and all-skipped registration runs are excluded. A rerun receives a new report, and scanner or comparison artifacts created before that attempt are rejected. Expired or oversized artifacts are reported as unavailable, not as passing checks.

For release scans, the public report retains the raw scanner archive and counts remaining fixable HIGH/CRITICAL findings after applicable VEX. Unknown and lower severities remain available in that archive. For reproducibility checks, it retains the comparison archive, including diffoscope output when produced. Scorecard SARIF and release-verification logs are retained when available.

## Verified import

The importer was run in Rivendell `dev2` against [candidate attempt 49087745598](https://github.com/HeimdallOS/heimdall/actions/runs/49087745598). It recorded the failed builder setup and the absence of scan/comparison evidence. It did not turn that preparation failure into a CVE or reproducibility verdict.

[Terminal recording](import.cast) and [imported report](/reports/supply-chain-49087745598-1/).

The [manual workflow run](https://github.com/HeimdallOS/heimdallos.github.io/actions/runs/49088962659) also passed and opened a report pull request for the earlier failed release dry-run. This verifies dispatch and report creation; it does not prove that a schedule has fired.

## Reviewing and undoing an import

Review the report pull request before merging it. Compare its source run and attempt with the linked workflow, and inspect the retained raw evidence. To undo a mistaken import, revert that report's commit through a pull request. To suspend collection, disable `import-supply-chain` in Actions; existing evidence remains available.

## Frequently asked questions

### Does a green importer mean the release is secure?

No. It means the importer completed. The report preserves failing source jobs and scanner findings.

### Why can a report contain no scanner counts?

The build may have failed before scanning, or the current attempt's evidence may be unavailable. The report explains the missing evidence and leaves those checks unproven.

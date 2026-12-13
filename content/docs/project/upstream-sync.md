---
title: How HeimdallOS follows Talos Linux
description: How signed upstream proposals, skip rules, conflict drafts, and repeat-run tracking keep HeimdallOS close to Talos Linux.
weight: 25
verified: main (upstream tooling), 2026-12-13
---
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright The HeimdallOS Authors. -->

HeimdallOS needs upstream fixes while retaining its own release infrastructure and changes. The upstream bot compares Talos Linux commits with the fork, prepares signed cherry-picks, and sends overlapping changes to a separate draft for review. It does not merge changes.

## What the bot follows

The initial sources are upstream `main` and `release-1.15`. Version 1.15 is the HeimdallOS line in `tests/redteam/lines.yaml`; that file's 1.14 entry is an upstream test baseline, not a HeimdallOS release line. New patch tags form separate proposals. Prerelease tags are included while upstream 1.15 is unreleased. Commits after the latest tag form a branch-tip proposal, and `main` forms a weekly batch.

The `heimdall-upstream` workflow is scheduled for Mondays at 06:23 UTC on a GitHub-hosted runner. It processes both sources serially and leaves self-hosted runners available for releases. Scheduled workflows have not fired since 11 December 2026, so the recorded checks used explicit runs; a configured schedule is not evidence that a check ran.

## How commits are classified

| Classification | Meaning |
| --- | --- |
| Already present | The change is an ancestor, has a cherry-pick trailer, or has the same stable patch ID as a local commit. Ancestors are excluded from the new-commit inventory. |
| Already proposed | A merged or pending proposal ledger records the upstream commit. |
| Clean | The commit does not touch files changed by HeimdallOS since the merge base. Git still has to apply it and CI still has to pass. |
| Conflict | The commit touches fork changes, mixes policy paths with other changes, or is a merge commit that needs a mainline choice. |
| Skipped | Every changed path matches a skip rule, or a maintainer has recorded a reason for that exact commit. |

A conflict classification means review is needed; it does not necessarily mean Git reports conflict markers. Git applies ordinary patches where possible. For an unresolved cherry-pick, the tool aborts the operation and lists the files in the draft ledger. A mixed commit containing upstream CI stays unapplied. Maintainers use the upstream link to resolve it; unresolved markers never enter source files.

Cherry-picks retain upstream authorship, the upstream sign-off, and the `(cherry picked from commit …)` provenance line. The committer adds a DCO sign-off. Ledgers under `hack/heimdall/upstream/state/` and the remote `upstream-sync/*` branches prevent repeat proposals, including closed PRs. Keep unmerged proposal branches: deleting both an unmerged branch and its ledger makes those commits eligible again.

## What we skip and why

The policy is in [`skip.yaml`](https://github.com/HeimdallOS/heimdall/blob/1a21fd71c/hack/heimdall/upstream/skip.yaml). It skips a path-based commit only when **every** changed path matches. A useful fix bundled with an excluded file is sent for review, not silently discarded.

- Sidero workflow infrastructure is replaced by HeimdallOS workflows and runners.
- Upstream website content is excluded because its documentation has no reusable license. HeimdallOS publishes independently written documentation from its own runs.
- Base-system hypervisor management is excluded as described in ROADMAP section 9: it was immature at the fork and coupled VM shutdown to node lifecycle operations. The planned replacement is an optional virtualization extension.
- OS identity and release-tag files use HeimdallOS branding and release versions.

The policy does not exclude Talos fixes merely because Sidero Labs authored them. Inherited source keeps its MPL-2.0 notice.

## Recorded check

On 13 December 2026, the tool ran in the existing `dev` pod on Rivendell. This checks the sync tool and real upstream Git history; it does not boot or validate a new OS image.

```sh
python3 hack/heimdall/upstream/sync.py --branch main --dry-run --output /tmp/w3-sync-main.json
```

The recorded output was:

```json
{"branch": "main", "counts": {"clean": 3, "conflict": 3}, "proposals": []}
```

[Terminal recording](main-dry-run.cast) · [Full inventory](main-dry-run.json)

![The main dry-run result](main-dry-run.gif)

The three clean commits cover Kubernetes-free node registration, Darwin QEMU address ranges, and Hydrophone progress output. The other three touch fork build/test files or upstream website content. No commit was pushed by this dry-run.

The real `release-1.15` run opened [draft PR #109](https://github.com/HeimdallOS/heimdall/pull/109). Its only new upstream commit prepares `v1.15.0-rc.0` and mixes Sidero CI, release branding, a module change, and release notes. The draft records it as unresolved without importing those changes. It is not a completed upstream backport.

```sh
python3 hack/heimdall/upstream/sync.py --branch release-1.15 --output /tmp/w3-sync-release.json
```

[Release proposal recording](release-proposal.cast) · [Release inventory](release-proposal.json) · [Public test report](/reports/2026-12-13-upstream-sync/)

![The release proposal result](release-proposal.gif)

## Running and reviewing a proposal

Use a clean checkout, Git, Python 3.9 or later, and GitHub CLI credentials for the repository. Tests run in a development pod or CI. The workflow accepts `branch` (`all`, `main`, or `release-1.15`) and `dry_run`; manual dispatch defaults to dry-run. A dry-run fetches refs and writes a JSON report but does not publish branches, PRs, or issues.

Read every upstream link and reason in the proposal body. Check its ledger and diff, then run CI and `e2e-qemu` before merging code. A PR opened with `GITHUB_TOKEN` does not trigger ordinary PR workflows: maintainers must dispatch validation explicitly. Reports distinguish sync-tool validation from OS tests that did not run.

There is nothing to undo after a dry-run beyond removing its local JSON output. To reject a proposal, close its PR or issue and retain the unmerged proposal branch as the deduplication record. Revert a merged code change through the usual reviewed PR process.

## Frequently asked questions

### What happens when Actions cannot create pull requests?

The bot pushes the proposal branch and opens an issue containing the same commit list and a compare link. The job summary names the setting **Allow GitHub Actions to create and approve pull requests**. A maintainer can open the compare link without changing that setting. The tool does not change repository or organization settings, and retries reuse the existing PR or issue.

### Does it need a Claude or Copilot token?

No. Classification, cherry-picks, deduplication, and publication are deterministic and use only Git and the GitHub API. The workflow uses `GITHUB_TOKEN`; a maintainer can also run the tool with an existing `gh` login.

### Why is a known commit still in the inventory?

The inventory explains what was considered, including commits already proposed or present by patch ID. It is not a list of changes applied to the OS. An existing weekly batch is kept intact; additional main commits wait for the following week's batch.

### Why did a cherry-pick fail?

Read the draft's filenames and upstream link. Resolve the change against HeimdallOS behavior and run CI before marking the draft ready. An overlap is not permission to restore Sidero infrastructure or replaced branding.

# Test reports

Each JSON file in this directory is one test report, and the website renders all of them at <https://heimdallos.github.io/reports/>, grouped by version. A report collects the results of one or more CI runs of [HeimdallOS/heimdall](https://github.com/HeimdallOS/heimdall) for one commit, plus the scenario tests and the coverage measured for it.

A report must never claim more than was run. A suite that the release pipeline is expected to run but that did not run is listed with the status `not-run`, and a number that the tool did not report is `null`, which the page shows as a dash.

## Adding a report

`scripts/import-run.py` reads workflow runs through the GitHub API and writes a report. Every job of every run becomes a suite. The script reads the job log to count results where it knows the format: Go test packages, govulncheck and osv-scanner findings. CodeQL findings come from the code scanning API when the token may read it. Suites from the list of expected suites that no job ran are added as `not-run`.

```bash
python3 scripts/import-run.py --version v1.14.0 \
  --run 48675045984 --run 48663731966 \
  --scenario "First cluster in QEMU|pass|https://example.org/first-cluster.cast|https://example.org/log|1 control plane, 1 worker" \
  --coverage 41.3 --coverage-link https://example.org/coverage.html
```

The token comes from `GH_TOKEN`, `GITHUB_TOKEN` or `gh auth token`.

## Compliance reports

The proposed `compliance` workflow checks a published installer in QEMU using
Hydrophone or Sonobuoy, Pod Security admission, kube-bench and Kubescape.
Its triggers cover the release dependency graph, weekly edge runs and manual dispatch.
These are workflow capabilities; a report only records checks that actually ran.
The diagnostic run `49057764565` was cancelled before cluster boot and supplies
no conformance or benchmark result.

When `import-run.py` finds a `compliance-summary` artifact, it imports one suite
per check and takes the tested version and source commit from the artifact.
Without that evidence a green compliance job is unverified (`not-run`); a failed or cancelled job retains its outcome. The report uses the workflow branch when the tested version is unknown.
If GitHub has removed a job log, the report keeps the status from the Jobs API,
leaves counts empty and records that the log is unavailable.

The compliance importer polls completed runs hourly and groups new reports in
one pull request per UTC week. Completed release runs that contain the compliance job are dispatched to individual report PRs. A manual `run_id` also uses a separate pull request.
Preparation failures are retained even when there is no summary artifact; in
that case the report names the workflow branch and does not invent a tested
release or test counts. Scheduled execution must be verified with
`workflow_dispatch` while GitHub scheduled triggers are unavailable.

The importer reads the public source repository with the site's own token.
A release workflow cannot dispatch it across repositories with its default
`GITHUB_TOKEN`. The site therefore discovers completed releases at its next hourly poll and opens their report PRs with its own token. No secret is created by this workflow.

`/reports/compliance-latest/` points to the highest source run ID, regardless of when older evidence was imported.

The importer also retains `e2e.log` and JUnit files from the dedicated conformance artifact under `/reports/evidence/<run-id>/`. Each report links those files in its optional `evidence` list (`name`, `link`). Expired artifacts cannot be recovered.

`summary.json` has the format `heimdall-compliance/1`:

| Field | Meaning |
|---|---|
| `format` | `heimdall-compliance/1` |
| `version` | The version that was checked |
| `commit` | The commit its images were built from |
| `context` | `installer` (image with digest), `kubernetes` (server version), `mode` (full or quick selection), `backend` (runner), `run_id` and `run_url` |
| `cluster` | `controlplanes` and `workers` |
| `suites` | One entry per check, with the fields of a report suite plus `score`: the Kubescape compliance score, or for kube-bench the share of passed checks among passed and failed ones, in percent |

Findings of kube-bench and Kubescape count as failures, as they do for the other scanners. The page shows the score in the suite's notes. The `site` workflow builds and validates each report before merge.

## Format

The format is described by [schema.json](schema.json) (JSON Schema). This is version 1.

| Field | Type | Meaning |
|---|---|---|
| `schema` | integer | Format version, `1` |
| `id` | string | Report ID; must equal the file name without `.json`. Also the page URL: `/reports/<id>/` |
| `title` | string | Short title shown in the list |
| `version` | string | Release tag (`v1.14.0`), or a branch name such as `main` for unreleased code. Reports are grouped by this field |
| `repository` | string | GitHub repository the commits belong to, `HeimdallOS/heimdall` by default |
| `commit` | string | Full SHA of the commit the report is about |
| `date` | string | When the report was made, RFC 3339 in UTC |
| `runs` | array of URLs | The workflow runs the report was made from |
| `notes` | string | Anything the reader must know to read the report correctly |
| `suites` | array | One entry per test suite, see below |
| `scenarios` | array | One entry per scenario test, see below |
| `coverage` | object | `percent` (number or `null` when not measured) and `link` (URL or `null`) |
| `kind` | string, optional | `tests` (the default) or `verification` for a model-checking report, see below |
| `verification` | array, optional | One entry per model-checked configuration, see below |

A suite:

| Field | Type | Meaning |
|---|---|---|
| `name` | string | `<workflow> / <job>` for imported jobs, or the name of an expected suite |
| `status` | string | `passed`, `failed`, `skipped`, `cancelled`, `in-progress` or `not-run`. For scanners, findings count as a failure |
| `passed`, `failed`, `skipped` | integer or `null` | Counts that the tool reported; `null` when it reported none |
| `unit` | string | What the counts count: `Go packages`, `vulnerabilities`, `findings`, `tests`; empty when there are no counts |
| `link` | URL or `null` | The job log |
| `commit`, `ref` | string, optional | Set when the suite ran on a different commit than the report's `commit`; the page shows it next to the suite |
| `date` | string, optional | When the job finished |
| `notes` | string | How to read this suite's result |

A scenario is a test of a whole user task on a real cluster, such as creating a cluster or upgrading it:

| Field | Type | Meaning |
|---|---|---|
| `name` | string | What the scenario does |
| `verdict` | string | `pass`, `fail` or `not-run` |
| `recording` | URL or `null` | The terminal recording (asciinema cast or GIF) of the run |
| `link` | URL or `null` | Details: the log or the documentation page made from the run |
| `notes` | string | Conditions of the run, such as the images used |

## Model-checking reports

A report with `kind` set to `verification` comes from the `heimdall-verify` workflow, which runs TLC, the TLA+ model checker, on the specifications under `verification/tla` in a repository, such as HeimdallOS/heimdall and HeimdallOS/discovery-service. Each README next to a specification states its invariants in plain words. The page shows these reports with a model-checking table instead of suites, scenarios and coverage. `suites` still lists one entry per configuration, so tools that read only suites see the result, `scenarios` is empty and `coverage.percent` is `null`.

Some configurations describe the code before a fix, or a known limit, and are expected to violate an invariant. Such a configuration passes when TLC finds the violation, which shows that the model can still find the problem.

A model-checked configuration:

| Field | Type | Meaning |
|---|---|---|
| `target` | string | What the specification models, such as `reset-quorum-guard` |
| `spec`, `config` | string | Paths of the specification and the TLC configuration under `verification/tla` |
| `description` | string | What the configuration checks, from its first comment |
| `invariants` | array of strings | The invariants TLC checked |
| `expect` | string | `hold` when no invariant may be violated, `violation` when one is expected to be |
| `expectedInvariant` | string or `null` | The invariant expected to be violated |
| `outcome` | string | `hold`, `violation` or `error` when TLC did not finish |
| `violated` | string or `null` | The invariant TLC found violated |
| `trace` | array of strings | The actions of the counterexample, in order |
| `statesGenerated`, `distinctStates`, `depth` | integer or `null` | The size of the state space TLC explored |
| `seconds` | number or `null` | How long TLC ran |

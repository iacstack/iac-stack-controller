# CI, regression and release validation

The project preserves the existing test coverage while avoiding the full Kubernetes matrix on every contribution. See [CONTRIBUTING](../CONTRIBUTING.md), [test commands](../tests/README.md) and [release process](../RELEASE_PROCESS.md).

See the [proposed delivery process](delivery-preview.md) and [branch lifecycle review](branch-lifecycle.md) for the migration plan.

## Workflows and triggers

| Workflow | Trigger | Purpose |
| --- | --- | --- |
| [CI / pull request validation](../.github/workflows/validate.yml) | Every PR, main push, manual, reusable release core | Path-aware checks; stable CI gate. Each PR selects at most one Kind profile. Main push repeats relevant core checks only. Manual runs all contribution checks. |
| [IaCStack E2E em Kind](../.github/workflows/iacstack-kind-e2e.yml) | Daily 05:00 UTC, manual, reusable | Full 12-job regression (2 engines × 6 groups); internal smoke profile for relevant PRs. |
| [Security checks](../.github/workflows/security.yml) | Daily 05:30 UTC, manual, reusable | CodeQL/govulncheck; Trivy all images in full profile. Code-only profile for Go PRs. |
| [Image build and smoke](../.github/workflows/image-build.yml) | Reusable only | Three target builds and runtime smoke checks; called by relevant CI and release. |
| [Documentation build check](../.github/workflows/documentation-check.yml) | Reusable only | Hugo build preview; no deployment privileges. |
| [Documentation](../.github/workflows/documentation.yml) | Manual | Build preview or publish GitHub Pages from main when requested. |
| [Documentation consumer acceptance](../.github/workflows/documentation-acceptance.yml) | Example/acceptance PR changes, manual | PRs run the Checkov plan-only lab; manual runs public registry acceptance both engines and optionally authenticated Infracost. |
| [Container images and Helm chart](../.github/workflows/container-images.yml) | Manual on main | Complete core, regression, security, image build and smoke before publishing OCI artifacts. |
| [Draft GitHub release](../.github/workflows/github-release.yml) | Manual on main | Verify publication source and OCI artifacts; draft only. |

Scheduled workflows use the default branch and UTC (05:00/05:30 UTC = 02:00/02:30 in São Paulo at UTC-3). GitHub can delay scheduled runs and may disable them for inactive public repositories. Nightly failure is investigated by maintainers; it is not a required check for unrelated contributions.

## Change-aware pull request checks

Routing is implemented and self-tested by [scope.py](../.github/ci/scope.py). The CI workflow always starts and exposes one final **CI gate**; selected jobs must succeed, unselected jobs must be skipped. A routing failure or missing expected result fails the gate. Changes use the checked-out PR merge commit versus the base SHA; missing base history or unknown paths fall back to broader checks. Diff whitespace is checked on scoped runs. The rules combine when several paths change.

| Changed files | Required CI checks |
| --- | --- |
| Root Markdown, governance, repository docs | Lightweight diff/routing check |
| Website content/theme | Hugo preview |
| Published executable examples | Hugo, contract, Kind smoke; Checkov lab via separate acceptance workflow |
| Go code / Go modules | Formatting, dependency consistency, unit/race, vet, build, envtest, contract, code security, Kind smoke; API also Helm |
| CRD/config | Go, contract, Helm, Kind smoke |
| Helm chart | Helm, contract, Kind smoke |
| Dockerfile, engine licenses or security gate | Image builds/smoke and full security; Docker/license changes also Kind smoke |
| Contract tests | Contract |
| E2E harness (`tests/e2e/**`) | Contract and full Kind regression, no separate smoke |
| Acceptance scripts | Contract and separate Checkov exercise |
| Workflow or CI routing changes / unknown paths | All applicable contribution checks; changes to the Kind workflow itself select full Kind on PRs |

The smoke profile runs OpenTofu quickstart in one disposable Kind cluster, including chart install, create/update/drift, upgrade/rollback and uninstall checks in the existing harness. It is not a substitute for the 12-job regression. The full profile already includes quickstart and replaces the separate smoke when selected. Release evidence still requires the existing source and revision checks. Main pushes run only the relevant core checks because PR smoke and security already run on the merge candidate; nightly and release protect against integration changes. Direct pushes to main are discouraged; use branch protection.

Do not require the 12 regression matrix jobs or path-filtered workflow statuses in branch protection. Require the exact observed CI gate status and maintainer review; examine separate Checkov checks when affected. Maintainers can request full regression for changes affecting claims, destroy, state adoption or concurrency. PRs are not released automatically, and do not get package-write or Pages deployment credentials.

## Full regression

The configured scenarios, including quickstart, remain in six groups per engine. Run **IaCStack E2E em Kind → Run workflow** for the full suite, or run a targeted local scenario as described in the [E2E guide](../tests/e2e/README.md). Only the bounded `summary.json` artifact is retained for seven days: Git commit/tree, engine/group/selected scenarios, native step outcome, actual exit code and timings when known. It never infers per-scenario success from logs. Raw diagnostics (including stdout/stderr) stay on the runner during the job and are not uploaded; they are not guaranteed to survive disposal of the hosted VM. Reproduce locally with `--diagnostics DIRECTORY` in a private environment for full investigation, then review any material before sharing it. Missing or inconsistent execution metadata cannot produce a passing summary; test exit codes and regression gates remain unchanged. Full runs on main may be reused by publication only if the exact source SHA, successful conclusion, workflow identity, schedule/manual event and all 12 named successful jobs match. PR smoke runs or successful runs from older commits cannot satisfy release regression.

## Release gates

For new releases, use the [manual qualification checklist](release-qualification.md) and the
[package-once workflow](release-artifact-promotion.md). The following publication behavior
describes the legacy rebuild workflow used for v0.1.0. The new promotion path verifies and
copies the accepted OCI digests; it does not rebuild during promotion.

A release is a separate maintainer action. Core validation runs every time (Go, API/contract, Helm, Hugo, workflow lint), as do security and image builds/smoke. Full regression runs in parallel unless exact-SHA evidence is supplied. Publication requires all four reusable jobs to succeed. Security scans and image smoke builds currently construct their targets separately, and publication rebuilds for OCI attestations; the package-once promotion path described above provides exact digest promotion without that rebuild.

After publication, run the consumer acceptance workflow with the release version; both engine jobs must pass for consumer acceptance. Infracost requires an explicitly enabled authenticated job and is recorded as skipped otherwise. EKS acceptance is separate and manual according to release impact. Then create and review the GitHub Release draft. Do not announce a fully validated release before reviewing these results, licensing and known limitations. See [release process](../RELEASE_PROCESS.md).

Timings are not guaranteed; record actual CI durations before setting optimization targets. No coverage scenario is removed by this trigger refactor.

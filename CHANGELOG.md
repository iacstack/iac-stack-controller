# Changelog

Notable changes are recorded here. Releases use Semantic Versioning; prereleases do not guarantee a stable API.

## v0.9.2 — Unreleased candidate

- New installations serve alpha and beta for the seven core CRDs and optional Composition. Kubernetes prefers and stores beta. Use the matching CLI and Controller. Existing installations need a separate upgrade review. See [ADR 0043](docs/adr/0043-beta-new-installations.md).

## Unreleased

### 0.9.0 candidate

- Request one or several stacks through an optional namespaced `IaCStackComposition`. Review a pinned catalog offering and track child UIDs, readiness and the next action. Deleting a parent retains suspended children and may leave billable resources.
- Subscribe to specific public output keys with `checkOutputKeys`. Inspect direct and transitive exposure with `kubectl iacstack impact STACK --outputs`. An eligible change can trigger a read-only Check. Applying changes still follows the normal approval and claim path.
- The Controller retains current reconciliation evidence. Native history depends on engine retention and access. Operators of experimental builds must inventory old history fields before migrating.
- Both extensions default to disabled. Upgrade the seven existing CRDs before activation. Composition requires its own alpha CRD and admission policy. Review the guarded return to 0.8.7 before enabling either extension.
- Kind coverage includes Argo Workflows and Tekton Pipelines with Terraform and OpenTofu. EKS and integrated Backstage operation were outside this validation.

[Setup and recovery](docs/platform-090-en.md) · [Instalação, uso e retorno à 0.8.7](docs/platform-090-pt-br.md)

## [v0.8.7](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.7)

- Serve beta alongside alpha for the seven resources. Keep alpha storage and use the canonical workflow intent for both spellings.
- Select the repository root with an omitted path or dot. Preserve explicit integrations on upgrade.
- Add operator diagnostics, reviewed plan hints and runtime preparation for reference runners. See [migration and limitations](docs/design/rfc-012-api-beta.md).

## v0.8.6 — Distribution candidate

- Target Linux amd64 and arm64 for the Controller and runners. Keep the six CLI targets and the 0.8.5 execution contract.
- Update Terraform to 1.17.3 and OpenTofu to 1.13.13. Add a generic Ansible Runner 2.4.3 image with the IaC Stack CLI. Supply projects, inventory, transports and additional dependencies at run time.

## v0.8.5 — Public outputs and execution metadata

- Select public outputs explicitly and consume their native JSON values through same-namespace dependencies with managed claims.
- Keep a confirmed destroy of a stack with input references visible to its dependencies across reconciliations.
- Collect optional public execution metadata in `executionData`. These values do not affect execution inputs or authorization.
- Show execution and outstanding drift separately in the CLI. Keep existing command aliases for pinned workflows.
- Upgrade CRDs before starting the controller. Review the [contract and limits](docs/adr/0029-native-public-output-composition.md) before opting in.

## v0.8.0 — Workflow generation and independent consumers

- Generate native workflow YAML locally with `kubectl iacstack generate workflow`. Review the output and the versioned scripts before deployment.
- Align the chart and default image with the v0.8.0 target. Verify each consumer against its exact contract and deployment before enabling writes.

- Install the standalone kubectl plugin on Linux, macOS or Windows. Follow the Argo or Tekton quickstart for your environment.
- Keep destroy approval bound to the current intent across suspension and reject obsolete plans. Preserve Argo Continuous inputs through claim acquisition.

### Changes carried forward from the closed v0.7.0 preview

The preview had no release. Use v0.6.0 as the published upgrade and rollback baseline.

- Preserve strings, booleans, numbers, lists and objects in one `intent.inputs` object. Use `--input-json KEY=JSON` for typed RunRequest values and `--input KEY=VALUE` for text. Replace only an allowed, existing value of the same type. [Reader compatibility and migration](website/content/docs/operations/helm-lifecycle.md#check-retained-inputs-before-rollback-legacy-inputs) cover retained status and terminal requests that can block rollback to a string-only reader.
- Mark [Tekton producers](website/content/docs/reference/tekton-roles.md) in platform-authored Pipelines. Keep the unmarked literal profile. Verify the bound decision, gate when required, running apply TaskRun, claim and final evidence separately.
- Keep current fleet observations distinct from the original execution generation. A valid timer edit can preserve approval identity and wait start after status catches up. Stale observations remain unknown.
- Choose a namespaced Argo WorkflowTemplate or Tekton Pipeline directly by name inside an administrator-configured native profile. Static aliases retain precedence. Restrict template authors and apply admission policies before sharing a profile.
- Separate infrastructure intent from scheduling and retry edits. Preserve the evidence of a converged base across equivalent individual requests. Keep uncertain outcomes blocked and re-evaluate real changes under the normal authorization and claim rules.
- Opt in to periodic read-only checks with a separate checker identity. The default remains governed reconciliation. A missing or incompatible checker blocks the check.
- Review inline plans through Kubernetes, inspect retained attempts by sequence and use the standalone kubectl plugin. Engine retention and RBAC limit what history can show. External artifact downloads can require additional credentials.
- Start with managed approval on an existing Kubernetes cluster, local Kind or an EKS sandbox. Kind and Kubernetes store state on a PVC. The EKS guide uses an S3 backend. Review and verify destruction before releasing persistent state.
- Update the seven CRDs in place before upgrading the controller. Keep their UIDs and the previous static bindings. Drain active work and disable incompatible features before any rollback. See the [upgrade guide](website/content/docs/operations/helm-lifecycle.md).

## v0.6.0 — Periodic remediation windows, delegated retry and dependency checks

- Keep Argo as the default. Add experimental Tekton aliases, native PipelineRun and TaskRun observations, and one managed decision through a CustomRun. Existing aliases keep their original contract.
- Limit the start of periodic drift remediation with opt-in allow and deny schedules. Preserve the origin of retries. Expose execution closure, next opening, retry eligibility and blocking reason.
- Add immutable retry and read-only check requests, scoped impact discovery and optional checks on verified output changes. Separate approval from the technical claim and opt in to verification of the sanitized review bytes.
- Add five cache-derived metrics. No new dashboard installation or durable history service is required.
- Upgrade from v0.5.0 by applying all seven CRDs before Helm. Retain the original four and keep their UIDs. Preserve bindings, identities and state. Read the [migration limits](website/content/docs/reference/qualification-v060.md) before any downgrade. This entry describes the candidate scope. Qualification and public release are separate decisions.

## v0.5.0 — Fleet observability and individual Day2 requests

- Add opt-in `OnDemand` reconciliation and immutable `IaCStackRunRequest` operations with explicit allowed overrides, preconditions, bounded admission/retention, attempt snapshots and CLI diagnostics. Omitted reconciliation mode remains `Continuous`; individual requests retain authorization, approval and execution exclusivity.
- Add optional Prometheus collection, fleet metrics, an importable native Grafana dashboard with filters and read-only state drilldowns, plus optional alerting examples. Prometheus/Grafana are not installation dependencies.
- Provide concise English and Portuguese guides and a complete Day2 example. The Policy Gate workflow remains unchanged and optional; the three official Controller/runner image targets do not embed Policy Gate.
- Offer current project-owned material under Apache-2.0. Earlier license grants and upstream notices remain valid; Terraform, OpenTofu, base packages and dependencies retain their own terms.
- Scope this pre-1.0 release to Kind qualification on Terraform and OpenTofu. Separate 40/42-case candidate regressions, 14 embedded governance checkpoints, real fleet/dashboard checks and limitations are recorded in [the technical evidence](docs/design/evidence/rfc-002-003-kind-20261223.md). EKS/AWS execution and demos are deferred to a later Labs session; no cloud qualification or production-readiness claim is made.
- Upgrade from v0.4.0 by applying all four candidate CRDs explicitly in place before the Helm upgrade, including the new `IaCStackRunRequest` CRD. Preserve the existing stack UID, aliases, backend and state key. Defaults remain two replicas and cluster-wide watching; existing workflows and runtime output aliases remain compatible. Exact packaged installation/upgrade and release security/distribution gates must pass before promotion.

## v0.4.0 — Operational diagnostics

- Add read-only `kubectl iacstack status STACK -n NAMESPACE` for stack, reconcile request and attempt diagnostics without Workflow read permissions. Workflow logs and artifacts still have their own permissions.
- Report when a request is waiting for the active attempt, distinguish an unavailable request from a missing one, and only show policy decisions linked to the displayed execution.
- Document the JSON status contract and exit codes, including valid partial responses.
- The controller, CRDs, runner execution contract and scheduling behavior are unchanged. Keep the existing namespaces, modules and state when upgrading from v0.3.0.

## v0.3.0 — Multi-namespace execution

- Watch IaCStacks cluster-wide by default in the Helm chart; opt out with `controller.watchAllNamespaces: false` to preserve the previous watch scope.
- By default the chart’s workflow alias executes in the stack namespace (`namespaceMode: stack`). An explicitly registered workflow namespace remains fixed. Set up Argo, WorkflowTemplates and runner identities in execution namespaces before enrolling them.
- Accept new registry output keys `executionBinding`, `executionProgress`, `authorizationRequest` and `executionResult` as aliases of `resolvedSource`, `state`, `authorization` and `result`. Reject conflicting pairs; Argo parameter names and payloads are unchanged. `intent` and `approvalRequest` are unchanged.
- Upgrade: review the watch scope and keep existing fixed aliases, namespaces and backend state unless intentionally migrating. See the [Helm lifecycle guide](https://iacstack.io/docs/operations/helm-lifecycle/).

## v0.2.0 — Reconciliation triggers

- Add opt-in calendar-based drift checks with five-field cron and a named IANA time zone, as an alternative to the existing drift interval. Existing interval manifests retain their behavior.
- Add delegated on-demand reconciliation for existing stacks through a named request slot. It shares the same execution and authorization path and does not grant stack edit or approval access.
- Add read-only `kubectl iacstack list` for fleet triage by namespace, label, and state. The summary distinguishes managed approval from ordinary waiting and identifies the recorded Workflow without displaying inputs or credentials.
- Correlate a reconciliation request or calendar slot with the recorded attempt and Workflow in status and controller logs.
- Add bounded fleet-health metrics for approval, drift, and failed or blocked stacks. Metrics do not replace attempt-level audit evidence.
- Offer optional tracing for the controller only, disabled by default. It does not instrument Argo or workflow steps.
- Separate active workflow handling from scheduling the next attempt, without changing the execution contract.
- Finalize stacks with the Retain policy without listing namespace dependencies; existing workflows still follow the usual lifecycle.
- Upgrade: apply all candidate CRDs, including `IaCStackReconcileRequest`, before upgrading the controller. Helm does not upgrade objects under its `crds/` directory. See [reconciliation triggers](docs/reconciliation-triggers.md).

## v0.1.1 — Controller maintenance

- Update the controller Go toolchain and dependencies.
- Keep CodeQL, govulncheck and the controller image vulnerability gate. The Terraform and OpenTofu reference runners still build and run smoke tests, but are not included in this pipeline's image vulnerability scan. This does not fix upstream runner findings.
- Keep Policy Gate optional. EKS homologation used Policy Gate v1.0.0 as a separate executable in a lab runner; this release does not bundle it into the public controller or reference runner images.

## v0.1.0 — First full release

This is the first full distribution of IaC Stack Controller, based on the alpha.3 candidate. The product is still pre-1.0; this is not a stable API or production-support guarantee.

- Review plans, follow steps and logs, retrieve artifacts, and approve the exact plan from the terminal without opening Argo Workflows UI.
- Keep Argo Workflows as the execution engine and preserve the optional governance and manual approval paths for Terraform and OpenTofu.

Acceptance of the final `v0.1.0` packages is tracked separately. The alpha.3 test results are historical evidence, not a claim that the versioned `v0.1.0` artifacts have passed.

## v0.1.0-alpha.2 — first community prerelease candidate

IaC Stack Controller brings existing Terraform and OpenTofu automation into a Kubernetes API-first declarative lifecycle without prescribing a single enterprise pipeline. This is an experimental prerelease, not a production-readiness or compatibility guarantee.

### Added
- Apache-2.0 licensing for project-authored code, contribution and security policies, governance, maintainers, changelog and issue/PR templates.
- Third-party engine license texts and image/chart license notices for new distributions. Terraform 1.17.2 remains BUSL-1.1; OpenTofu 1.13.11 remains MPL-2.0.
- Path-aware PR checks, scheduled/manual full regression and explicit release gates.
- Draft GitHub Release workflow linking OCI digests, chart version and publication source commit.
- Bilingual getting-started navigation (Kind, existing Kubernetes, EKS), workflow integration guides and comparisons with Tofu Controller and Burrito.

### Product capabilities
- Kubernetes `iacstack.io/v1alpha1` API, Go operator, stack dependencies, retries, drift scheduling, suspend, retain and destroy lifecycle.
- Argo Workflows integration with configurable workflow aliases and execution contract/CLI, including optional authorization.
- Versioned Terraform/OpenTofu runners and OCI Helm chart. Existing IaC code and state can be adopted with a validated single-writer handoff.

### Changed
- Align chart, runner references, examples and manual acceptance defaults to this candidate.
- Consumer acceptance polling tolerates a workflow not yet created while waiting for the approval node.

### Validation and known limitations
- The preceding full regression passed 12/12 jobs for both engines ([regression evidence](https://github.com/iacstack/iac-stack-controller/actions/runs/46649309556)); the CI refactor passed 18/18 jobs ([CI evidence](https://github.com/iacstack/iac-stack-controller/actions/runs/46654202433)). These are historical results, not evidence for this candidate.
- Candidate-specific full regression, release security/build checks, anonymous OCI access and published consumer acceptance must be recorded before publishing the GitHub Release.
- Linux/amd64 only; API and execution contract are alpha. Argo Workflows is the only supported execution adapter.
- EKS integration is a reference guide, not a certified or fully tested environment. Checkov and Infracost examples are plan-only exercises and reusable analysis steps; Infracost requires authentication.
- Six narrowly scoped HIGH exceptions in OpenTofu 1.13.11 remain subject to the existing release policy. No vulnerability-free claim.
- Review third-party distribution/attribution and rights before announcement. See [third-party notices](THIRD_PARTY_NOTICES.md).

### Upgrade
- No intentional change to the IaCStack schema or controller reconciliation logic compared with alpha.1. Follow the [Helm lifecycle guide](https://iacstack.io/docs/operations/helm-lifecycle/); drain active attempts, preserve state and use matching chart and runner versions.
- Do not overwrite alpha.1. Use a fresh sandbox before upgrading an existing installation.

## v0.1.0-alpha.1 — 2026-12-01

### Added
- Go Kubernetes operator and `iacstack.io/v1alpha1` IaCStack API, dependency coordination, reconciliation, drift scheduling, retries and retain/destroy lifecycle.
- Argo Workflows adapter, execution contract and optional `iacstack` CLI with authorization claim.
- Terraform and OpenTofu runner images, OCI Helm chart and release security gates.
- Documentation, reference workflows and development E2E matrix covering both engines.

### Verification and limitations
- The initial artifact publication completed successfully from commit `f628083ead080e79f1ec6f0630c1e35ff1215d84` ([CI evidence](https://github.com/iacstack/iac-stack-controller/actions/runs/46640503767)).
- Linux/amd64 only; alpha API is experimental. Independent consumer acceptance and real EKS validation remain pending.
- Six narrowly scoped HIGH exceptions in OpenTofu 1.13.11 were accepted by the release gate. This is not a vulnerability-free claim.
- The artifacts predate the repository license and attribution files; see [third-party notices](THIRD_PARTY_NOTICES.md). Do not overwrite the alpha.1 tag with subsequent builds.

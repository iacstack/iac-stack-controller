# Feature candidates — unscheduled opportunity backlog

This is a living inventory of possible improvements for the IaC Stack ecosystem. **Unprioritized candidates are not planned releases, delivery commitments, support claims or v1.0 acceptance criteria.** Explicitly promoted candidates are marked and tracked in the product roadmap; no dates or target versions are assigned to the remaining candidates. A candidate may be accepted, reshaped, deferred indefinitely or rejected after feedback from actual adopters. The [product roadmap](product-roadmap.md) remains the source of truth for committed work.

## How to evaluate a candidate

- Start from a recurring operator or platform-engineering problem, ideally with reproducible examples or adopter feedback.
- Prefer a reference workflow, GitOps pattern, CLI or client improvement over controller changes. Add a controller contract only when the problem genuinely requires a platform-level guarantee.
- Preserve Kubernetes RBAC, immutable execution identity, existing approvals, policy boundaries, and Git as the source of declarative intent. No automatic infrastructure changes outside the registered workflow.
- Assess adoption value, maintenance cost, compatibility, security, observability and qualification effort. If accepted, define a scoped RFC or issue and explicit acceptance criteria before scheduling it.
- Do not interpret the numbering below as an implementation order or a release promise.

## Operations and governance

### FC-001 — Temporary drift-remediation quarantine

**Problem:** emergency changes made outside Git can be valid hotfixes; immediately reverting them may prolong an incident. A permanent suspension, conversely, can be forgotten.

**Candidate:** an authorized, time-limited, auditable pause of *automatic drift remediation* for an existing stack. Continue detecting and surfacing drift while the exception is active. Record scope, reason, operator identity and expiry; integrate with CLI, Backstage, MCP and Grafana only if the contract is accepted.

**Boundary:** not a bypass of approval, a modification of Git-managed YAML, an entitlement to apply, or a general pause of first-time provisioning. At expiry, resume the normal fresh check, governance and applicable remediation windows; never reuse stale approvals or automatically adopt changed infrastructure. Evaluate whether a separate request mechanism and bounded retention are needed. The existing suspend behavior, approvals and RFC-005 drift windows may cover some use cases already.

### FC-002 — Lifecycle expiration for temporary stacks

**Problem:** preview, development and proof-of-concept environments can be forgotten, consuming money and increasing exposure.

**Candidate:** opt-in expiry or TTL with visible deadline, optional notification/grace period and an explicit lifecycle policy. Consider notification and safe suspension first; governed destroy only if an operator deliberately configured it.

**Boundary:** never delete cloud resources or Kubernetes intent merely because a clock expired. A teardown must follow the existing registered workflow, evidence, approval and deletion policy. Consider GitOps ownership, dependency safety, extension and cancellation semantics, recovery after restart, notifications and protection of shared resources before implementing.

### FC-003 — Progressive fleet rollout

**Problem:** a bad shared module or configuration update can affect many otherwise independent stacks at once, overwhelm quotas or expand the blast radius before anyone can react.

**Candidate:** a reference GitOps/workflow pattern for canaries and staged waves, with bounded concurrency, explicit health/approval checks, stop-on-failure and a clear per-stack result. Start with versioned repositories, rollout commits and existing workflow primitives; only consider reusable orchestration contracts after genuine demand.

**Boundary:** avoid introducing a second deployment engine, bypassing stack governance, requiring cross-stack transaction semantics, or forcing automatic rollback. The existing [advanced rollout demo](product-roadmap.md#advanced-scenarios-after-the-current-validation-roadmap) is a learning path, not a commitment to a controller rollout scheduler.

### FC-004 — Explicit inter-stack exclusion

**Problem:** distinct stacks may accidentally target the same backend state or shared resource, so stack-local concurrency alone cannot guarantee exclusivity.

**Candidate:** evaluate explicit, operator-declared conflict scopes and safe queueing or rejection between stacks; prefer backend locking and correctly separated state ownership before adding any controller contract. Consider leases, identity, permissions, expiry, crash recovery and cross-namespace scope.

**Boundary:** do not infer ownership from arbitrary Terraform plans, scan provider state across tenants, replace Terraform/OpenTofu state locking or pretend to provide distributed atomicity. No automatic force-unlock.

## Visibility and diagnosis

### FC-005 — Structured change-risk summary

**Problem:** large plans create review fatigue and make destructive changes easy to miss.

**Candidate:** reuse existing sanitized plan reports and expose an optional machine-readable summary of add/change/replace/destroy plus a bounded list of critical resource addresses and policy findings. Surface this context in the CLI, Backstage and MCP before approval; preserve preview and exact saved-plan integrity.

**Boundary:** runner/reporting and clients should own tool-specific interpretation. The controller should not parse Terraform HCL/JSON indiscriminately or replace policy evaluation. Never expose secret values, raw state or unrestricted artifact contents, and never invent risk information when evidence is unavailable.

### FC-006 — State lock and interrupted-execution diagnosis

**Problem:** failures during apply or cancellation can leave an external backend locked, or infrastructure changed with an uncertain recorded outcome.

**Candidate:** use structured, tool-specific failure evidence to distinguish a state-lock conflict, technical failure and uncertain external outcome in diagnostics; provide safe operator guidance and references. A separately authorized Day-2 recovery procedure may be evaluated for a known lock and verified ownership.

**Boundary:** never automatically force-unlock, rerun an uncertain apply or infer correctness from process termination alone. Avoid storing credentials or raw backend state. Reuse existing retry eligibility and closure semantics.

### FC-007 — Bounded execution receipts and history

**Planned v0.9.0 scope.** See the [v0.9.0 roadmap](roadmap-v0.9.0-platform-intent.md#6-bounded-execution-history--operational-receipts) for implementation boundaries and acceptance. The original candidate is retained here for traceability.

**Problem:** stack status summarizes the current or most recent attempt. Prior execution history depends on retained workflow/request records and artifact/log retention, which may differ between engines and installations.

**Candidate:** assess a small immutable, queryable receipt per relevant attempt (identity, revision, timestamps, trigger, motor, outcome, policy/approval reference, artifact pointer), with explicit retention/size limits, RBAC and lifecycle semantics. Backstage and MCP could query the same source.

**Boundary:** do not accumulate an unbounded status array, store raw state/logs/plan data, or make the controller a general audit database. Prefer the existing request records, engine archives or external evidence storage if they meet the need. Define retention and evidence-deletion behavior before selecting an architecture.

### FC-008 — Resolved module and provider inventory

**Problem:** teams may not know which actual module/provider revisions are running across a large fleet, making upgrade impact and vulnerability response difficult.

**Candidate:** optional sanitized version inventory emitted by the runner, linked to the immutable attempt and source revision; query by fleet or namespace, ideally via CLI/client views. Assess Terraform/OpenTofu and non-Terraform workflows separately.

**Boundary:** do not resolve or download arbitrary modules in the controller, copy state contents, invent versions, or add unbounded module names/URLs as metric labels. Version provenance must come from actual observed execution.

## Integrations and adoption

### FC-009 — Pre-merge shared-module impact checks

**Problem:** a change in a shared module can reach many consumer stacks. A plan against one stack may not reveal downstream effects before a Git change is merged.

**Candidate:** a GitOps/CI reference pattern to identify affected consumers and request bounded, read-only checks for pinned revisions, building on the dependency/impact and check-request work of RFC-008. Present an actionable report before promotion or merge. Include direct and transitive impact and clearly mark unknown output-dependent changes.

**Boundary:** distinguish this from the existing RFC-008 event-triggered checks and graph. Do not duplicate them, create an apply request for a check, predict unrealized outputs, mutate state, or claim exact downstream plans before prerequisites are materialized. Start outside the controller.

### FC-010 — Independent IaC Policy Gate MCP server

**Problem:** agents authoring or reviewing infrastructure could benefit from structured policy evaluation and explainable findings without access to the execution plane.

**Candidate:** evaluate a separate server/use case in the MCP repository, exposing deterministic, read-only evaluation and policy diagnostics with the Gate's actual structured contract. Keep it independently released and scoped to authorized policy inputs.

**Boundary:** IaC Stack MCP is the active RFC-006 scope; Policy Gate MCP is explicitly deferred. See [RFC-006](design/rfc-006-mcp-integration.md). This candidate does not imply implementation, a release date or integration with the Controller binary.

## Scope exclusions

- RFCs 004–008 and approved in-development refinements remain tracked in their respective design/implementation records: Backstage self-service and composed Golden Path Builder, retry and remediation windows, Stack MCP, Tekton, dependency-oriented checks, and the approved observability projections. This backlog does not reschedule or duplicate those deliveries.
- The adoption, reference-workflow, documentation, interoperability and qualification work in the product roadmap remains independent.
- A generic Argo Workflow Builder, a new execution engine abstraction beyond the approved adapters, automatic rollback and unrestricted administrative actions are deliberately not candidates here. An accepted future need can justify a new assessment.

[Product roadmap](product-roadmap.md) · [Execution contract](iacstack-execution-contract.md)

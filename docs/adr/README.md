# Architecture decision records

These retrospective records explain the rationale for the Controller's durable architectural decisions and substantial contract/feature choices. Accepted means a design decision was adopted, not that every implementation appears in a released version. The [release qualification playbook](../release-qualification.md) and corresponding release records own evidence, compatibility and implementation scope. RFCs and contract documents continue to specify the detailed behavior; ADRs do not replace them.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-kubernetes-native-lifecycle.md) | Kubernetes-native lifecycle coordination, not an infrastructure executor | Accepted |
| [0002](0002-contract-and-registered-integrations.md) | Use a versioned execution contract and platform-registered integrations | Accepted |
| [0003](0003-execution-identity-and-claim.md) | Bind authorization to an exact attempt and serialize writes | Accepted |
| [0004](0004-policy-and-human-approval.md) | Keep deterministic policy, human approval and controller authorization separate | Accepted |
| [0005](0005-continuous-and-individual-requests.md) | Keep Continuous reconciliation and OnDemand operations distinct | Accepted |
| [0006](0006-drift-remediation-windows.md) | Constrain periodic drift remediation without blocking normal delivery | Accepted |
| [0007](0007-manual-retry-and-closure.md) | Delegate only evidence-bound manual retry | Accepted |
| [0008](0008-execution-engine-adapters.md) | Support Tekton as an opt-in alternative through adapters | Accepted |
| [0009](0009-dependency-impact-and-isolated-checks.md) | Detect dependency impact without cascading infrastructure mutation | Accepted |
| [0010](0010-observability.md) | Expose optional, truthful fleet observability without a monitoring dependency | Accepted |
| [0011](0011-consumer-boundaries.md) | Keep Backstage and MCP as independent, authorized contract consumers | Accepted |
| [0012](0012-release-provenance-and-documentation.md) | Qualify immutable artifacts and keep the documentation Kubernetes-first | Accepted |
| [0013](0013-apache-licensing-and-third-party-obligations.md) | Use Apache-2.0 for current project-owned material and preserve provenance | Accepted |

New design work starts by reading related records and identifying constraints that remain in force. Propose an ADR when a choice materially affects responsibilities, security, public contract, compatibility, integrations or long-term operability. Record context, options, decision, consequences, validation criteria and links; number records monotonically. A maintainer review accepts or rejects a proposal. To reverse or materially replace a decision, add a new ADR explaining the change and mark the earlier one Superseded with a link; preserve historical rationale. Do not use ADRs as release notes, implementation checklists or test reports.

- [ADR 0014 — Controller delivery cycle](0014-controller-delivery-cycle.md) — Accepted
- [ADR 0015 — Opt-in workflow registry](0015-opt-in-workflow-registry.md) — Superseded by ADR 0017
- [ADR 0016 — Execution intent separation](0016-execution-intent-separation.md) — Accepted for development
- [ADR 0017 — Native workflow references](0017-native-workflow-references.md) — Accepted for development
- [ADR 0018 — Native JSON inputs](0018-native-json-inputs.md) — Accepted for development
- [ADR 0019 — Lifecycle invariants](0019-lifecycle-invariants.md) — Accepted
- [ADR 0020 — Authorized execution profiles](0020-authorized-execution-profiles.md) — Accepted. Partially supersedes 0002 and 0008 for alias selection.
- [ADR 0021 — Tekton contract roles](0021-tekton-contract-roles.md) — Accepted for the v0.7 design. Tekton is supported in v0.8.0; the ADR preserves the original qualification context.

- [ADR 0022 · consumer-conformance-bundle](0022-consumer-conformance-bundle.md) · Accepted
- [ADR 0023 · review-and-drift-observation](0023-review-and-drift-observation.md) · Accepted
- [ADR 0024 · workflow-conformance-and-recipes](0024-workflow-conformance-and-recipes.md) · Accepted
- [ADR 0025 · external-target-ownership](0025-external-target-ownership.md) · Accepted
- [ADR 0026 · external-events-and-evidence](0026-external-events-and-evidence.md) · Accepted
- [ADR 0027 · independent-consumer-rollout](0027-independent-consumer-rollout.md) · Accepted
- [ADR 0028 · Generate native workflows from versioned, customizable recipes](0028-generate-native-workflows.md) · Accepted

- [ADR 0029 · Explicit native output composition and execution metadata](0029-native-public-output-composition.md) · Accepted for development

- [ADR 0030 · API aditiva e identidade canônica](0030-compatible-beta-api.md) · Accepted for development
- [ADR 0031 · Perfil nativo inicial e upgrade conservador](0031-native-argo-install.md) · Accepted for development
- [ADR 0032 · Preparação verificável e revisão por tentativa](0032-runtime-toolchain-review.md) · Accepted for development
- [ADR 0033 · CLI observável e distribuição por artefato](0033-operator-and-cli-distribution.md) · Accepted for development

- [ADR 0034 — Persisted stack composition](0034-persisted-stack-composition.md) — Accepted for development

- [ADR 0035 — Trusted admission for composition clients](0035-composition-admission.md) — Accepted for development

- [ADR 0036 — Verified per-key output impact](0036-selective-output-impact.md) — Accepted for development

- [ADR 0037 — Bounded controller attempt receipts](0037-bounded-attempt-receipts.md) — Superseded by 0038
- [ADR 0038 — Reconciliation state and external observation](0038-reconciliation-state-and-external-observation.md) — Accepted for development
- [ADR 0040 — Review a single native Controller 0.9.0 build on GitHub](0040-controller-090-hosted.md) — Proposed for v0.9.0 only
- [ADR 0041 — Independent native pairs for Controller 0.9.0](0041-controller-090-platforms.md) — Proposed for v0.9.0 only
- [ADR 0042 — Operational status and evidence](0042-operational-status.md) — Proposed for v0.9.1

- [ADR 0043 — Beta by default on new installations](0043-beta-new-installations.md) — Accepted for local v0.9.2 development

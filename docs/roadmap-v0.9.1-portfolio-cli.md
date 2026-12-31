# v0.9.1 roadmap — IaC Stack portfolio and standalone operator CLI

**Status:** maintainer-prioritized future scope after v0.9.0. Design, implementation, migration and qualification are pending. Do not modify the published v0.9.0 release or the Backstage v0.5.0 cycle to deliver this milestone. Start from the actual published v0.9.0 and verified component contracts.

## Goal and positioning

Present **IaC Stack** as the product/ecosystem brand: a Kubernetes-native infrastructure orchestration control plane, integrating existing automation and optional governance and self-service experiences. The name **IaC Stack Controller** remains the technically accurate component name, not the umbrella name for every capability. Preserve existing repository, artifact, API, command and compatibility identities unless an explicitly reviewed migration requires a change.

Show the complete portfolio together, with coherent responsibilities:

| Component | Responsibility | Repository |
| --- | --- | --- |
| IaC Stack Controller | Declarative intent, reconciliation, lifecycle and orchestration of approved workflows | [iac-stack-controller](https://github.com/iacstack/iac-stack-controller) |
| IaC Stack CLI | Operator terminal experience, diagnostics, validation and authorized operational requests | Proposed standalone `iacstack-cli` |
| IaC Stack for Backstage | Catalog and self-service, request tracking, authorized review and operational views | [backstage-plugin-iacstack](https://github.com/iacstack/backstage-plugin-iacstack) |
| IaC Stack MCP | Optional agent integration and authorized structured operational assistance | [iacstack-mcp](https://github.com/iacstack/iacstack-mcp) |
| IaC Policy Gate | Independent optional policy evaluation and evidence in existing governed workflows | [iac-policy-gate](https://github.com/iacstack/iac-policy-gate) |

The product experience and portfolio are unified; the components remain independently installable where supported. The Controller remains responsible for execution coordination, the workflow and runner for tool-specific changes, and the client interfaces for experience. The Gate does not become a required Controller dependency. Users may work directly through Kubernetes API and kubectl without Backstage or MCP.

## 1. Separate the operator CLI repository

- [ ] Extract the operator-facing `kubectl iacstack` plugin and its supported standalone entry points into a dedicated repository in the organization, provisionally `iacstack/iacstack-cli`; confirm naming and boundaries in Design. Preserve existing behavior, commands, flags, output formats, error codes, installations and platform support except for the explicit status changes in section 3. Identify and distinguish operator CLI from any internal runner/execution-contract executable or shared implementation; move only the operator-facing scope unless the design shows a justified compatible dependency.
- [ ] Map Go packages, public types, API schemas, CLI/Controller compatibility, tests, build tooling, documentation, releases and artifact ownership. Choose the smallest stable shared contract (versioned API/client module, generated clients or equivalent reviewed mechanism); avoid duplicated schema or release-lockstep dependencies and circular imports. Preserve current alpha/beta API compatibility, Composition, Outputs V2 and history behavior from v0.9.0 outside the status migration in section 3. Gate actions on explicitly supported runtime capabilities; do not infer compatibility merely from a version string.
- [ ] Preserve source/license/attribution history as appropriate and document migration. Retain existing released CLI artifacts, links, `kubectl iacstack` command, ZIP/checksums, Krew discovery and the installation journey even as new release artifacts move. Establish backward-compatible upgrade and rollback from the published Controller-hosted CLI; handle redirects or pointers instead of deleting old releases. Test Linux, Windows and macOS across the current supported architectures; no paid/private runner requirement.
- [ ] Give CLI its own documented SemVer lifecycle, release notes, build/test/release workflow and compatibility matrix against supported Controller versions, while allowing coordinated releases when useful. Independently test CLI against the installed Controller from actual packaged artifacts. Keep operator operation separate from CI/CD pipeline terminology.
- [ ] Keep the existing Controller release pipeline simple. Design reusable conventions and workflows without creating a pipeline for each historical version or duplicating maintainer instructions. Ensure callers can use the API and appropriate client without agent involvement. Preserve normal release integrity, attribution, authorization, and independent review; no unrelated feature or extra promotion gate.

## 2. Portfolio and documentation

- [ ] Update the public site/home, navigation, product overview, diagrams, README, introduction, Quickstarts, architecture reference, installation and operational docs in English and Brazilian Portuguese. Use **IaC Stack** as the main product name and component names only where the text describes that component. Keep established labels, technical identifiers, links, routes and historical release references where necessary; avoid global search/replace or breaking existing consumers.
- [ ] Provide a unified portfolio overview: the five components listed above, user problems, interoperability and responsibilities, optional versus required components, supported versions, installation links, use cases and progressive adoption paths. Show how a platform engineer authors an intent/capability, a squad consumes it, governance evaluates a change where configured, the Controller reconciles and CLI/Backstage/MCP present authorized state. Avoid presenting the portfolio as one mandatory bundle or claiming unqualified integration.
- [ ] Align product messaging, public repositories' descriptions/READMEs, cross-links, landing pages, examples, diagrams and version-specific release notes. Preserve separate component repositories and release versions, including Policy Gate's independent lifecycle. Review reference workflows, Krew/CLI installation and upgrade documentation after extraction using exact qualified releases.
- [ ] Use the existing IaC Stack site as a coherent documentation entrance, with component-specific guides or links to existing official docs. Keep Quickstarts short, with one clear supported installation action per step; provide advanced reference/compatibility details separately. Do not rewrite working version-pinned learning labs or unrelated docs without exercising the revised instructions.
- [ ] Update the private Maintainers product profiles, lifecycle runbooks, compatibility ownership and portfolio release orchestration for the new CLI repository through the existing reviewed process (G3 if process changes). Identify dependencies, release responsibility and evidence per component, and coordinate integration acceptance. Do not reorganize the other repositories or change already approved process requirements merely for branding.

## 3. One operational status vocabulary

**Operator goal:** read a stack once and know what happened, who acts next and whether a change is safe. This is a planned contract change, not just a CLI translation. The Controller owns the interpretation. Expose it through `status.summary` for the CLI, Backstage and MCP. Keep raw execution evidence distinct from the summary; a display label must never authorize a write.

### Compact status

Proposed `kubectl iacstack status` output for the same stack at successive observations:

```text
NAME       STATUS                  APPROVAL   DRIFT     NEXT ACTION   AGE
web-stack  Awaiting approval       Pending    Unknown   Review plan   4m
web-stack  Awaiting authorization  Approved   Unknown   Wait          5m
web-stack  Applying                Approved   Unknown   Wait          5m
web-stack  Ready                   Approved   In sync   —             6m
```

| Field | Meaning and proposed vocabulary |
| --- | --- |
| NAME / AGE | Stack name and time since creation. Label execution duration and condition age separately in detail. |
| STATUS | Overall state, not the raw execution phase: Queued, Running, Applying, Ready, Idle, Suspended, Blocked, Failed, Cancelled, Destroyed or Unknown. Prefer Awaiting approval, Awaiting authorization, Waiting for dependencies or Waiting for window when the cause is known. |
| APPROVAL | Human decision for this attempt: Pending, Approved, Rejected, Expired, Closed, Invalid, Decision changed or Unknown. Use a dash only when not applicable. |
| DRIFT | Detected, In sync or Unknown. Missing or stale evidence is not proof of synchronization. |
| NEXT ACTION | Replace the compact reason code with a supported action, e.g. Review plan, Check dependency, View logs, Verify outcome or Wait. Use a dash if none is needed. |

- [ ] Separate the decision from delivery and write permission. Read the accepted decision bound to this stack, attempt, workflow, gate and plan. Show Approved or Rejected once accepted, with delivery pending or confirmed in detail. Never infer approval from `Delivered`, success from a claim, or a fresh decision from an older attempt. A changed or invalid record must not appear actionable. `AuthorizationRequested` is technical, not another human review.
- [ ] **Use `DriftDetected` for both Stack and Composition, replacing `Drifted`.** The [Stack writer](https://github.com/iacstack/iac-stack-controller/blob/v0.9.0/internal/controller/attempts.go#L115-L128) and [Composition reader](https://github.com/iacstack/iac-stack-controller/blob/v0.9.0/internal/controller/composition.go#L361-L415) currently use different names. Match current child evidence, emit the same code for the child and aggregate when drift wins priority, and update counts, precedence, next actor, metrics and clients together. Keep higher-priority blockers visible. Also align the approval check with actual Stack conditions and review eligibility.
- [ ] In `describe`, show reason, owner, next action, phase, decision, delivery, closure and effect separately. If the outcome is uncertain after a write claim, direct the operator to verify the resource, not to retry blindly. Preserve technical evidence without exposing tokens.
- [ ] Reconcile the 40 detailed status fields with request, check, retry, policy, output and Composition views. Record each field's producer, allowed values or open format, missing/stale semantics and consumer mapping. Review bounded metric labels so known reasons do not silently become Unknown. No customer workflow changes are required for display normalization.

### Migration and acceptance

Direct renames of ambiguous status fields and values are in scope during pre-1.0. Do not require parallel legacy spellings solely for compatibility. Document old → new mappings and any breaking changes in JSON, filters, CRD printer columns, dashboards and integrations. Define mixed-version behavior and rollback for stored objects before shipping. Preserve unrelated commands, authorization gates and workflow contracts.

- [ ] Test Argo and Tekton with approval, rejection, expiry, changed decisions, stale evidence and delayed delivery. Verify that approval can coexist with pending technical authorization and that a failed run can have confirmed closure.
- [ ] In Kind, induce a real child drift, verify `DriftDetected` on the child and parent, then remediate and verify recovery. Cover stale child evidence, a simultaneous blocker and an unrelated healthy child. Verify the CLI, API and metrics agree; track Backstage and MCP evidence separately.
- [ ] Update English and Brazilian Portuguese guides with before/after examples and migration notes. Do not claim a client supports the new vocabulary until verified.

## 4. Delivery and acceptance

- Start with a Triage/Design pass after the 0.9.0 and Backstage 0.5.0 delivery/compatibility evidence is available. Inventory references to the umbrella/component names and CLI artifacts; compare separation alternatives, migration risks, repository ownership and shared contract versioning. Prepare the RFC/ADRs, release plan and compatibility matrix for review before implementation (G1).
- Verify the planned status changes and unchanged behavior of other commands, supported API versions, independent CLI build and installation with release packages on all supported OS/architectures, and real Kind CLI use (status, events, plans, approvals, requests, Composition, outputs and history when supported). Validate legacy CLI/Controller pairings within the declared compatibility window; report any unsupported combinations accurately.
- Qualify the relevant existing smoke and Kind suites and the new CLI/Controller integration matrix. EKS remains optional when explicitly selected for AWS-specific claims. Reuse valid evidence tied to unchanged inputs; no repeated full runtime qualification for merely editorial changes. Keep public GitHub runners and the existing simple distribution path where feasible.
- Verify all five portfolio entries point to the correct repository/docs and exact supported releases. Test bilingual site links and the public installation/first-execution path; identify default versus optional components clearly. Confirm previous official CLI artifacts and existing user instructions remain accessible.
- Use the normal supervised process: Triage → Design → G1 → Implement → independent Qualify/Document → separately authorized Publish. No repository creation, migration, rename, release or public-site change is implied by approval of this roadmap alone.

**Non-goals:** a new execution engine, broad Controller feature expansion, forced API/CRD or artifact renames, simultaneous version numbers across component repositories, mandatory Backstage/MCP/Policy Gate, or changes to the published v0.9.0 release or the ongoing Backstage v0.5.0 implementation.

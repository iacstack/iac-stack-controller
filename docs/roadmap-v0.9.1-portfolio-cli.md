# v0.9.1 roadmap — operational status and drift reporting

**Release scope:** sections 3 and 4 only. Build the Controller and operator CLI together from the existing repository, starting from the published v0.9.0. Backstage adoption is [planned for v0.5.1](https://github.com/iacstack/backstage-plugin-iacstack/pull/19) after the v0.5.0 release. Neither Backstage nor MCP delivery blocks this patch.

**Deferred:** the portfolio positioning and CLI extraction below remain future work, not v0.9.1 deliverables or prerequisites.

## Future portfolio goal and positioning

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

## 1. Separate the operator CLI repository (deferred)

- [ ] Extract the operator-facing `kubectl iacstack` plugin and its supported standalone entry points into a dedicated repository in the organization, provisionally `iacstack/iacstack-cli`; confirm naming and boundaries in Design. Preserve existing behavior, commands, flags, output formats, error codes, installations and platform support except for the explicit status changes in section 3. Identify and distinguish operator CLI from any internal runner/execution-contract executable or shared implementation; move only the operator-facing scope unless the design shows a justified compatible dependency.
- [ ] Map Go packages, public types, API schemas, CLI/Controller compatibility, tests, build tooling, documentation, releases and artifact ownership. Choose the smallest stable shared contract (versioned API/client module, generated clients or equivalent reviewed mechanism); avoid duplicated schema or release-lockstep dependencies and circular imports. Preserve current alpha/beta API compatibility, Composition, Outputs V2 and history behavior from v0.9.0 outside the status migration in section 3. Gate actions on explicitly supported runtime capabilities; do not infer compatibility merely from a version string.
- [ ] Preserve source/license/attribution history as appropriate and document migration. Retain existing released CLI artifacts, links, `kubectl iacstack` command, ZIP/checksums, Krew discovery and the installation journey even as new release artifacts move. Establish backward-compatible upgrade and rollback from the published Controller-hosted CLI; handle redirects or pointers instead of deleting old releases. Test Linux, Windows and macOS across the current supported architectures; no paid/private runner requirement.
- [ ] Give CLI its own documented SemVer lifecycle, release notes, build/test/release workflow and compatibility matrix against supported Controller versions, while allowing coordinated releases when useful. Independently test CLI against the installed Controller from actual packaged artifacts. Keep operator operation separate from CI/CD pipeline terminology.
- [ ] Keep the existing Controller release pipeline simple. Design reusable conventions and workflows without creating a pipeline for each historical version or duplicating maintainer instructions. Ensure callers can use the API and appropriate client without agent involvement. Preserve normal release integrity, attribution, authorization, and independent review; no unrelated feature or extra promotion gate.

## 2. Portfolio and documentation (deferred)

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
### Audit first, then normalize every ambiguous operational field

- [ ] Before renaming fields, inventory the 40 detailed status fields and look beyond them. Compare CRDs and their printer columns, Controller writers, engine adapters, JSON, CLI status (compact and legacy), describe, list, plan, requests, check, retry, history, impact, Composition, metrics and guides. Record current values, producer, consumer, meaning, proposed mapping or reason to keep each field. Flag additional ambiguities before applying changes.
- [ ] Apply the findings across the Controller and bundled CLI, not just the six compact columns. Distinguish request acceptance from plan approval; confirmed closure from success; policy permission from a completed apply; scheduled retry from manual eligibility; and baseline, current, stale and unavailable outputs from downstream impact.
- [ ] Align failure and wait reasons, owner and next action. Distinguish age since creation, condition age and last observation. Preserve distinct meanings for stale, unknown, absent and not applicable. Keep identifiers, hashes and timestamps intact where already unambiguous. Bound metric labels explicitly without losing known reasons to Unknown. Do not require customer workflow changes.
- [ ] Verify each changed mapping with focused cases and list the additional findings and their disposition in the implementation PR. Keep the compact view small; put supporting evidence in the detailed view.

### Adoption report for MCP and Backstage v0.5.1

- [ ] After implementation, publish a versioned Markdown crosswalk in the implementation PR. Identify the tested commit, old and new JSON paths and values, producer, precedence, freshness rules, actor, action and meaning. Distinguish verified behavior from proposals and gaps.
- [ ] Show sanitized inputs and expected CLI, structured MCP and Backstage views side by side. Cover approval, delivery, authorization, drift and recovery, policy, retry, closure, outputs and missing or stale evidence. Include fallback rules for older Controllers and reusable acceptance cases. Never substitute a diagnostic reason for an action: a healthy Ready/Verified Composition with no outstanding work needs no operator action.
- [ ] Link the report for both consumers. Backstage implementation follows v0.5.0, and neither consumer release is required for this patch.

### Migration and acceptance

Direct renames of ambiguous status fields and values are in scope during pre-1.0. Do not require parallel legacy spellings solely for compatibility. Document old → new mappings and any breaking changes in JSON, filters, CRD printer columns, dashboards and integrations. Define mixed-version behavior and rollback for stored objects before shipping. Preserve unrelated commands, authorization gates and workflow contracts.

- [ ] Test Argo and Tekton with approval, rejection, expiry, changed decisions, stale evidence and delayed delivery. Verify that approval can coexist with pending technical authorization and that a failed run can have confirmed closure.
- [ ] In Kind, induce a real child drift, verify `DriftDetected` on the child and parent, then remediate and verify recovery. Cover stale child evidence, a simultaneous blocker and an unrelated healthy child. Verify the CLI, API and metrics agree; track Backstage and MCP evidence separately.
- [ ] Update English and Brazilian Portuguese guides with before/after examples and migration notes. Do not claim a client supports the new vocabulary until verified.

## 4. Focused delivery and acceptance

1. Complete the field audit first, then implement the operational vocabulary and drift changes in section 3. Document the field mapping and affected commands. Leave the existing workflow contract, CLI packaging and release infrastructure in place.
2. Smoke-test the changed projections, including decision versus delivery, technical authorization, unknown evidence, reason codes and failure cases. Use small deterministic fixtures for edge cases rather than a cluster matrix.
3. Run a small scenario on a disposable **local Kind** cluster. Compare the live Stack and Composition with the operator CLI before drift, during a real child drift and after remediation. Verify the changed names, `DriftDetected` propagation, recovery and approval display. Save concise evidence tied to the candidate commit.
4. Reuse valid v0.9.0 evidence for unchanged behavior. No EKS, AWS, load test or broad regression rerun for this patch. Keep required CI and release integrity checks. Once focused acceptance succeeds, close and publish v0.9.1 via the normal protected GitHub release workflow.

**Not part of this patch:** standalone CLI repository, portfolio migration, additional engines, customer workflow redesign, changes to existing releases or publication of another component.

# Controller v0.9.0 roadmap — IaC Stack Composition, Output Contracts V2 and Execution History

**Status:** planned, maintainer-approved product direction; design, implementation and qualification are pending. This is the target scope for v0.9.0, with the published v0.8.7 as the baseline. Verify the installed release and corresponding API revisions before implementation. Field names and examples below are a proposed contract for the design stage, not an already supported API.

## Goal

**Canonical resource kind:** `IaCStackComposition` (IaC Stack Composition). It is the persisted high-level desired intent generated from a catalog template, not the catalog entry itself, not a transient RunRequest, and not a second execution engine. A composition always represents one or more ordinary IaCStacks; the direct `IaCStack` path remains equally supported. A squad normally consumes a capability or Golden Path in Backstage or its chosen IDP; the presented form is converted to the composition by that client. Humans/other tools may also submit the very same CR through GitOps, CLI or Kubernetes API without having to build the child manifests themselves.

Bring a platform-level abstraction into IaC Stack itself. A squad declares what it needs in business/domain terms; a platform team owns how that request maps to infrastructure. Both the direct technical path and the abstracted path use the same execution and lifecycle contracts. The portal must not be the exclusive interpreter of capabilities or Golden Paths.

Example: a squad requests a medium relational database for sensitive data. The platform selects the approved module and workflow, encryption, private connectivity and other domain-specific defaults. The squad does not need to know Terraform, Terraform modules, module variables, cloud account details or the execution engine.

This is additive and optional, not a separate product, a new execution engine, or a requirement to deploy Backstage.

The maintainer has also prioritized exactly two complementary initiatives for this release: **Output Contracts V2** and **Bounded Execution History**. They apply to ordinary IaCStacks as well as Composition. All other unscheduled features remain outside this release unless separately approved.

## 1. Architecture and responsibilities

```text
         Backstage | GitOps | CLI | Kubernetes API
                        |
                 IaCStackComposition             IaCStack (direct)
                        |                           |
       Git catalog -> Catalog reconciler           |
                        |                           |
            Generated IaCStack resources ----------+
                        |
            Existing IaCStack reconciler
                        |
              Argo Workflows / Tekton
                        |
             Existing workflow and runner
```

- One Controller distribution, binary, Helm chart and operating model. Introduce an independently testable catalog reconciler/package in the same controller manager; the existing IaCStack reconciler remains the authority for technical execution, drift, dependency readiness, actual changes, approvals, state ownership and operational requests.
- Two entry paths coexist. Direct existing IaCStack resources retain their current behavior; an IaCStackComposition is a higher-level desired intent whose children are ordinary IaCStack resources.
- One **new namespaced CRD** initially: `IaCStackComposition`. A catalog template is a versioned Git document, not another Kubernetes CRD, separate product or mandatory database. The platform automatically resolves it; humans may use Git and kubectl without agents or portal.
- The existing workflow contract remains unchanged. Templates do not execute code, access the cloud, implement policy engines, or perform privileged actions. Tools, workflow steps, execution identity, state and engine-specific details remain owned by the approved workflow and runner.
- The catalog reconciler composes and observes the IaCStack resources, not the Argo/Tekton runs directly. Avoid duplicating retry, approval, dependency, policy or drift machinery already in the Controller.
- Catalog support is optional through Helm configuration, with documented defaults and startup behavior. No catalog configuration must affect the existing direct path.
- Introduce the new API at an appropriate initial API maturity independently of the product version and existing v1alpha1/v1beta1 compatibility. Preserve existing aliases including workflowRef and pipelineRef semantics; internally use the canonical workflowRef.

## 2. Catalog definition (proposed)

- The platform configures one or more explicitly approved catalog sources, with namespacing/scope, pinned revisions and read-only access as required. Requesters reference catalog entries by platform-assigned name and explicit version, not arbitrary Git URLs, refs, paths or credentials. Support public/private repositories without giving requester access to credentials. Document the catalog directory/layout and discovery behavior.
- The template is declarative, readable and versioned. A capability is a single stack or a reusable composition; a Golden Path is a composition of capabilities/stacks. Avoid separate execution semantics and avoid building a general-purpose language.
- Each template describes metadata (stable name, version, display name/description), typed public parameter schema, allowed values, default/required/optional values, validation constraints, optionally display hints, and its stack specifications. Unknown parameters are rejected, not silently ignored. Preserve native JSON types, including arrays and objects where supported; distinguish unset from default and reject invalid inputs.
- Each stack entry has a stable logical ID, a literal existing IaCStack spec (sourceRef, workflowRef, inputs, reconciliation, lifecycle, etc.) and explicit typed bindings from request parameters to allowed fields. Fixed platform inputs cannot be overridden; default selection and simple declarative value mappings may be defined by the catalog. No arbitrary code, shell, untrusted interpolation, templated Kubernetes object injection or secrets in public parameters. Define allowable binding targets, precedence, validation, and field conflict rules during design.
- Use existing dependsOn, outputs and inputRefs for composition. Validate graph and logical references, detect cycles/duplicate IDs, translate logical child names to deterministic actual names, and preserve the existing output readiness/type/freshness and authorization contracts. Do not introduce value forwarding through the portal or copy sensitive outputs into parent status.
- Distinguish human Kubernetes caller identity, trusted GitOps synchronization service identity and a portal backend submitting directly. A Git author or requester label is not authoritative Kubernetes user identity; bind approved destinations/namespaces and use trusted attribution separately. The pre-admission PR/merge/sync timeline stays with the portal or GitOps provider; the IaCStackComposition only reports observed cluster state after admission.
- Visibility and consumption permissions are independent. A template or capability may be platform-only, available to specific groups/namespaces, or reusable internally within allowed Golden Paths without being independently consumable by squads. Enforcement must not depend on hiding a UI menu; define authorization for Kubernetes API/GitOps and any optional Backstage integration.
- Pin two independent revisions: the catalog template content and each child workload source (module, playbook or script). Where the integration supports immutable Git revisions, validate any declared release/tag against its expected commit and emit the resolved commit in the generated sourceRef.version; a pinned catalog alone cannot prevent a moved module tag. Preserve the existing workflow contract for resolving and pinning the effective source.
- Document immutable published catalog version behavior. Resolve a version to an exact Git revision/digest; a later catalog edit must not silently change existing requests. Define explicit upgrade/rebinding semantics, previews, failures and rollback before allowing update or replacement; keep prior pinned definitions available for troubleshooting and recovery.

### Proposed single-capability template
```yaml
name: relational-database
version: 1.0.0
parameters:
  size:
    type: string
    enum: [small, medium, large]
    required: true
  dataClassification:
    type: string
    enum: [internal, sensitive]
    required: true
stacks:
  - name: database
    spec:
      sourceRef:
        repository: https://github.com/org/infra.git
        path: modules/database
        version: v2.0.0
      workflowRef:
        name: governed
      inputs:
        encrypted: true
        publicly_accessible: false
    bindings:
      inputs.size:
        parameter: size
      inputs.classification:
        parameter: dataClassification
```

The example chooses security settings in the catalog, not in a hard-coded Controller database handler. Repository and versions are illustrative; the actual generated revision must be pinned as described above. The actual module decides what its input values mean. A template may use Terraform/OpenTofu, Ansible, a custom script, or any approved workflow implementing the existing contract. Composition through the existing dependency API makes a web-server Golden Path (compute then configuration), for example, a different catalog entry, not a new hard-coded request type.

## 3. IaCStackComposition API (proposed)

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackComposition
metadata:
  name: payments-db
  namespace: payments
spec:
  templateRef:
    name: relational-database
    version: 1.0.0
  parameters:
    size: medium
    dataClassification: sensitive
```

The Catalog reconciler validates authorization and the typed intent, resolves the exact template revision, creates the normal IaCStack child and records its identity. The same algorithm handles a Golden Path of six or more children with native `dependsOn`, `outputs` and `inputRefs`. The composition remains declarative after submission; it owns aggregate desired/observed state for its exact children, rather than being marked complete merely on creation. The example uses only current IaCStack fields:

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: payments-db-database
  namespace: payments
spec:
  sourceRef:
    repository: https://github.com/org/infra.git
    path: modules/database
    version: v2.0.0
  workflowRef:
    name: governed
  inputs:
    encrypted: true
    publicly_accessible: false
    size: medium
    classification: sensitive
```

The generated API version must match a supported served version on the candidate; the example uses v1alpha1 for compatibility, not as a decision to regress the existing beta API. Names and labels shown are illustrative. Creation, update and deletion must bind to stable request/child identities rather than names alone.

### Reconcile behavior and lifecycle

1. Resolve the version from a trusted configured source; validate the entire composition, parameter schema, authorization, allowed workflow references and namespace before creating any children. Missing/unavailable template, invalid input or ambiguous identity blocks with an actionable safe status. A partial API failure is not success.
2. Produce a deterministic render, optionally expose a bounded sanitized preview, derive unique stable child identities and create ordinary IaCStack resources idempotently. Reconcile only resources owned by the exact parent; never silently adopt or overwrite an unrelated direct stack of the same name. Handle concurrency, duplicate events, parent/child updates and controller restarts without duplicate stacks or attempts.
3. Track child identity/revision and observed conditions. Show progress through creation, planning, approval, execution, verification, drift and errors based on actual child observations; distinguish not observed, waiting, partial, failed, stale and complete. Do not infer approval or readiness solely from creating a resource. Include a concise next action and the child reference, not raw logs, plans, tokens or credentials.
4. Preserve child execution modes, existing workflow and policy gates, approvals and retry semantics. No implicit authorizations, no auto-approval and no fallbacks to another execution path. OnDemand stacks wait for authorized RunRequests; the parent status must honestly show that state. Define how users request authorized Day-2 operations without redundant APIs or privileges.
5. Design update, suspension, explicit template upgrades, remediation, cancellation and deletion for generated compositions. Parameter change must resolve against the pinned template, with existing approvals/reconciliation applied to any changed child; no unreviewed rewrites, state key changes or replacement. Protect generated children from unauthorized direct changes and define legitimate platform overrides. A request deletion must not accidentally cascade into infrastructure destruction. Respect existing Retain/Destroy behavior, explicitly authorized governed teardown, dependency ordering and incomplete cleanup recovery. Do not use garbage collection as a shortcut around these decisions.
6. Bound reconciliation, retries, caches, event/status fan-out and aggregate status; use stable fingerprints, watches and backoff, and size limits for schemas, graphs and inputs. Never leak secrets, state, arbitrary code or sensitive outputs in API, logs, metrics or rendered manifests. Ensure minimal RBAC, namespace isolation, trusted sources and a least-privilege controller identity. A user who can submit a IaCStackComposition must not thereby obtain unrestricted access to IaCStack creation, privileged workflows, destinations, service accounts or cloud accounts.

## 4. Interfaces, experience and compatibility

- Extend the existing kubectl plugin with catalog discovery (authorized templates/versions), inspect input schema, request generation/validation, preview where safe, apply-compatible YAML, and request status/list/diagnostics. Define command names during design. Standard GitOps and kubectl remain sufficient, with no AI or portal requirement. Make it easy to identify the next action and child stack when blocked, pending approval, stale or partially complete.
- Prefer consuming the same template schema and IaCStackComposition from Backstage rather than duplicating interpretation and output binding in frontend/backend. Preserve UI composition and authoring, My Requests, transport modes (GitOps and direct Kubernetes API) and host identity integration. Map existing capability/Golden Path definitions where feasible, provide compatibility/migration guidance, and coordinate the separate Backstage roadmap and release cadence. The Controller release must work with no portal and current clients can continue using direct IaCStack. No forced rewrite or breaking migration of existing Backstage 0.4/0.5 workflows.
- MCP/other portals can use the same documented Kubernetes API, with existing authorization; no new mandatory HTTP service. Observability includes bounded parent/child status, request/phase counts and conditions without sensitive or high-cardinality dimensions.
- Document two simple progressive adoption journeys in EN/PT-BR: direct IaCStack (unchanged) and catalog-driven intent (single capability, then composed Golden Path). Show catalog file, request, generated IaCStack, actual approval and status. Include instructions for platform ownership, explicit versions, updates and cleanup, plus troubleshooting. Keep quickstart minimal and detailed architecture in a separate guide.

## 5. Output Contracts V2 — selective dependency impact

Promote the output-contract initiative from [Intelligent Planning & Drift](https://github.com/iacstack/iac-stack-controller/issues/1#issuecomment-8090761410) into v0.9.0. Build on RFC-008, existing native public outputs, `inputRefs` and verified output-change checks rather than introducing a parallel dependency engine.

- Define a versioned, additive contract for explicitly declared public outputs: stable producer and output identity, type, observed revision/attempt, freshness/availability and granular change fingerprints. Preserve native JSON types and deterministic comparisons; distinguish absent, null, unknown, stale and confirmed unchanged. Keep sensitive values outside public contracts and avoid exposing values through fingerprints or telemetry.
- Resolve each consumer's explicit dependencies to the relevant producer output keys or compatible declared contract scope. Preserve existing `dependsOn` readiness, `inputRefs` authorization and same-namespace boundaries. Legacy consumers remain correct even if their precise dependency set is unknown; do not assume an undeclared output is irrelevant.
- When a verified producer output changes, identify direct and genuinely affected downstream consumers, deduplicate read-only checks and retain cause/correlation. If only database subnet outputs change, a database consumer may need checking while an unrelated compute consumer does not. A check must not itself authorize a write or automatically apply; existing policy, approval and reconciliation rules remain authoritative.
- For Composition, reuse the same model for generated and directly declared IaCStacks. Never duplicate dependency or output resolution in the catalog, Backstage or CLI. Expose a bounded explanation of which output revision changed, which consumers are affected or unknown, and why a check was or was not requested.
- Define compatibility/migration with v0.8.7, including explicit fallbacks, optional adoption, safe handling of schema or type changes, missing producers, retries, concurrency and stale observations. No new required output declaration for existing users.
- Acceptance: demonstrate native scalar, object and list outputs, unrelated versus affected consumers, no-change, missing/stale evidence, type changes, and transitive dependencies; verify a single logical check per relevant change across restart and both workflow engines. Prove that existing direct stacks and v1alpha1/v1beta1 readers remain compatible and that neither output observation nor impact evaluation bypasses approval or authorizes an infrastructure change.

## 6. Bounded Execution History — operational receipts

Promote [FC-007](feature-candidates.md#fc-007--bounded-execution-receipts-and-history) into v0.9.0. Provide an engine-independent, Kubernetes-accessible operational history with a common read contract for CLI, Backstage, MCP and other clients. Prefer existing immutable request records and engine archives where they meet the requirement; decide any additional persistence and API representation in design rather than committing to a new database or CRD.

- Identify an attempt by stable stack UID, sequence/attempt identity, intent and resolved source revision, workflow engine and bound execution identity, trigger/request reference, timestamps, outcome/conditions, and linked policy/approval and artifact references where observed.
- Preserve an immutable terminal receipt and distinguish live observations of an active attempt from a recorded terminal result. Unknown, interrupted, partially observed and expired evidence must remain explicit; no fabricated historical backfill or claim that a missing artifact implies success or failure.
- Correlate ordinary stacks and Composition children to the exact parent identity and template revision. Present a bounded, consistent history of a composed request and its constituent attempts without copying or maintaining separate truth in parent/portal status.
- Support authorized list and inspect by namespace, stack and attempt, with bounded pagination/retention, indexes as appropriate, predictable cleanup and clear expired/missing/forbidden distinctions. Specify retention configuration, storage limits, upgrade behavior, recovery and how records remain available under permitted lifecycle transitions. Avoid an ever-growing status array, raw logs, full plans, state, credentials or sensitive outputs.
- Expose useful CLI history and attempt inspection, link prior attempts to existing diagnostic references, document the stable API contract and coordinate with Backstage My Requests/Operations and MCP. The feature is usable without a portal; do not duplicate Backstage's pre-admission Git/Scaffolder journal.
- Acceptance: create, update, retry, approval/rejection, cancellation/interruption and drift checks under both engines; correlate exact attempts after restarts and repeated observations, retain distinguishable outcomes from several successive attempts and expose composition-child history. Verify namespace isolation, observed versus unavailable artifacts, pagination/retention, bounded size, legacy compatibility and no changes to approval or execution permissions.

## 7. Delivery work and acceptance

- [ ] **Qualify/design:** confirm scope against v0.8.7 candidate contract, existing Backstage catalog/schema, and adopter tests. Describe the API, catalog location/access, resolution/validation, reconciliation, RBAC, lifecycle decision table and compatibility in a focused RFC/ADR; finalize exact fields after review. Decide whether the catalog schema can directly evolve existing capability/Golden Path definitions instead of designing parallel models.
- [ ] **Core contract:** API types, generated CRD/OpenAPI schema, Helm integration, validations, typed schema and deterministic catalog resolution/rendering, structured errors and pinned versions. No mandatory new database, separate process, CRD for templates or service.
- [ ] **Reconciler:** stable parent/child correlation, graph composition, existing typed outputs, status and next actions, idempotence, lifecycle/finalizer/ownership, minimal permissions and optional operation. Preserve the current reconciler and APIs.
- [ ] **Output Contracts V2 and execution history:** design and implement the two additive contracts in sections 5 and 6, including compatibility and both direct and composed stacks. Reuse existing dependency and request mechanisms. Document API, storage/retention, CLI and client integration; qualify selective checks and exact attempt correlation on both engines.
- [ ] **Clients:** CLI, user-facing diagnostics, docs, practical examples and integration contract for the Backstage roadmap. Coordinate rather than duplicate the plugin's responsibilities.
- [ ] **Validation:** unit tests for schemas, mappings, deterministic rendering, version pinning, graph/reference validation and failure recovery; API and integration tests for bad inputs, unavailable definitions, collisions, restart, edit, approval, drift, deletion/retain, and multi-squad namespace/RBAC. Test security invariants with controlled lab fixtures; no unauthorized effects. Demonstrate actual generated resources, not only rendered YAML or simulated UI.
- [ ] **Kind acceptance:** mandatory existing smoke and complete Kind matrix, including direct IaCStack regression on both Argo and Tekton and native JSON/legacy compatibility. Add catalog-based single-capability and multi-stack Golden Path through each engine; verify create/readback, typed parameter/output mapping, wrong inputs and references, policy/approval wait and rejection, success and drift reconciliation, update/restart/duplicate behavior, controlled cleanup, and installed chart upgrade from accepted baseline without changing existing stack identities. Verify both human kubectl/GitOps submission and client contract. Version tests and fixtures in the repository; re-use valid results tied to identical candidates where appropriate. EKS is optional, explicitly selected when verifying AWS examples; do not imply EKS/production support from Kind.
- [ ] **Composition parity:** reuse the existing [Backstage VPC → EC2 → NGINX fixture](https://github.com/iacstack/backstage-plugin-iacstack/blob/2e4bdd2b914945a05d9ff118677da51cb0d43c58/docs/golden-path-085.md) as a contract comparison, not as proof of real infrastructure qualification. Compare rendered child specs, workflow refs, resolved child source revisions, destination/namespace, typed list/object handoffs, dependsOn/inputRefs, and lifecycle. Avoid requiring the plugin at runtime. Add a bounded six-child composition: one IaCStackComposition, exactly the intended child set, aggregate state non-ready whenever any required child is blocked or not yet observed; recover and converge without duplicates. Include authorized/unauthorized namespace-scoped human submission, approved GitOps/portal service identity, and unchanged direct IaCStack in the matrix.
- [ ] **Additional acceptance:** include independent tests for granular output impacts and bounded execution receipts as defined above in the complete Kind qualification. Verify legacy direct stacks and both supported API versions after upgrade. Reuse valid existing coverage rather than duplicating it.
- [ ] **Release:** use normal repository maintainers (qualify, design, implement, qualify/test, release) and existing generic public GitHub Actions release workflow; no extra gate or paid private runner created merely by this roadmap. Publish only after real evidence for the candidate and ordinary maintainer approval. Keep v0.8.7 release remediation independent.

### Definition of success

A squad can request a capability or composed Golden Path through Backstage or another IDP, yielding one clear IaCStackComposition manifest (also usable directly via Kubernetes/GitOps). No knowledge of the technical implementation or hand-authoring of the children is required. The platform defines the reusable template and only exposes appropriate parameters. The new reconciler creates the equivalent ordinary IaCStack resources, then reports their actual lifecycle and governance. A platform engineer can continue to use the current technical API unchanged. A verified output change can be traced to the affected consumers without unnecessarily checking unrelated ones, and operators can follow exact prior execution attempts without depending on a particular workflow UI. No second product, executor or mandatory portal is introduced.

## Non-goals for v0.9.0

- A separate Catalog product, independent execution engine, orchestration language, new cloud-specific resource model or arbitrary code evaluator.
- Replacing Argo CD/GitOps or native deployment tools; the intent layer composes infrastructure only.
- Forced migration of current IaCStack CRs, arbitrary user-supplied repositories/workflows or external infrastructure access, or bypassing existing approval and policy.
- Moving all Backstage UI/host RBAC into the Controller, adding a mandatory Backstage dependency, or promising concurrent release of every portal integration.
- Other unscheduled candidates, including full Structured Change Summary, advanced Drift Evidence & Classification, general Intelligent Automation & Verification, fleet rollout, TTL, new adapters and broad brownfield features. Preserve existing behavior; neither of the two approved additions requires those initiatives.

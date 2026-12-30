# Controller v0.9.0 roadmap — IaC Stack Composition

**Status:** planned, maintainer-approved product direction; design, implementation and qualification are pending. This is the target scope for v0.9.0, not a claim that v0.8.7 has been published. The running release and the corresponding API revisions must be verified before implementation. Field names and examples below are a proposed contract for the design stage, not an already supported API.

## Goal

**Canonical resource kind:** `IaCStackComposition` (IaC Stack Composition). It is the persisted high-level desired intent generated from a catalog template, not the catalog entry itself, not a transient RunRequest, and not a second execution engine. A composition always represents one or more ordinary IaCStacks; the direct `IaCStack` path remains equally supported. A squad normally consumes a capability or Golden Path in Backstage or its chosen IDP; the presented form is converted to the composition by that client. Humans/other tools may also submit the very same CR through GitOps, CLI or Kubernetes API without having to build the child manifests themselves.

Bring a platform-level abstraction into IaC Stack itself. A squad declares what it needs in business/domain terms; a platform team owns how that request maps to infrastructure. Both the direct technical path and the abstracted path use the same execution and lifecycle contracts. The portal must not be the exclusive interpreter of capabilities or Golden Paths.

Example: a squad requests a medium relational database for sensitive data. The platform selects the approved module and workflow, encryption, private connectivity and other domain-specific defaults. The squad does not need to know Terraform, Terraform modules, module variables, cloud account details or the execution engine.

This is additive and optional, not a separate product, a new execution engine, or a requirement to deploy Backstage.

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

### Architectural comparison: Crossplane

Crossplane's [Composite Resource (XR), XRD and Composition](https://docs.crossplane.io/latest/composition/composite-resources/) pattern is a relevant reference: a platform defines an API and the composition behind it, then reconciles the generated resources and their observed state. IaC Stack Composition intentionally adopts that architectural principle, not Crossplane's specific API or implementation. The Git template describes both the exposed input schema and the desired child stack composition; the persistent IaCStackComposition instance is analogous to an XR, not the Crossplane Composition definition itself. The existing IaCStack children already use governed workflows for tool-specific execution and lifecycle.

Do not require a generated CRD/XRD for each catalog offering, Crossplane providers, a second function pipeline, or a new resource-specific execution engine in v0.9.0. The distinction and advantage are that the platform can compose existing Terraform/OpenTofu modules, Ansible playbooks and other conforming automations without replacing its tools, state, policies or underlying execution workflows. The same composition is consumable through any IDP and the Kubernetes API. Use the [Composition revision model](https://docs.crossplane.io/latest/composition/composition-revisions/) as a design reference for pinned, explicit template upgrades and stable child identity, without importing the default behavior or adding Crossplane as a dependency.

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

## 5. Delivery work and acceptance

- [ ] **Qualify/design:** confirm scope against v0.8.7 candidate contract, existing Backstage catalog/schema, and adopter tests. Describe the API, catalog location/access, resolution/validation, reconciliation, RBAC, lifecycle decision table and compatibility in a focused RFC/ADR; finalize exact fields after review. Decide whether the catalog schema can directly evolve existing capability/Golden Path definitions instead of designing parallel models.
- [ ] **Core contract:** API types, generated CRD/OpenAPI schema, Helm integration, validations, typed schema and deterministic catalog resolution/rendering, structured errors and pinned versions. No mandatory new database, separate process, CRD for templates or service.
- [ ] **Reconciler:** stable parent/child correlation, graph composition, existing typed outputs, status and next actions, idempotence, lifecycle/finalizer/ownership, minimal permissions and optional operation. Preserve the current reconciler and APIs.
- [ ] **Clients:** CLI, user-facing diagnostics, docs, practical examples and integration contract for the Backstage roadmap. Coordinate rather than duplicate the plugin's responsibilities.
- [ ] **Validation:** unit tests for schemas, mappings, deterministic rendering, version pinning, graph/reference validation and failure recovery; API and integration tests for bad inputs, unavailable definitions, collisions, restart, edit, approval, drift, deletion/retain, and multi-squad namespace/RBAC. Test security invariants with controlled lab fixtures; no unauthorized effects. Demonstrate actual generated resources, not only rendered YAML or simulated UI.
- [ ] **Kind acceptance:** mandatory existing smoke and complete Kind matrix, including direct IaCStack regression on both Argo and Tekton and native JSON/legacy compatibility. Add catalog-based single-capability and multi-stack Golden Path through each engine; verify create/readback, typed parameter/output mapping, wrong inputs and references, policy/approval wait and rejection, success and drift reconciliation, update/restart/duplicate behavior, controlled cleanup, and installed chart upgrade from accepted baseline without changing existing stack identities. Verify both human kubectl/GitOps submission and client contract. Version tests and fixtures in the repository; re-use valid results tied to identical candidates where appropriate. EKS is optional, explicitly selected when verifying AWS examples; do not imply EKS/production support from Kind.
- [ ] **Composition parity:** reuse the existing [Backstage VPC → EC2 → NGINX fixture](https://github.com/iacstack/backstage-plugin-iacstack/blob/2e4bdd2b914945a05d9ff118677da51cb0d43c58/docs/golden-path-085.md) as a contract comparison, not as proof of real infrastructure qualification. Compare rendered child specs, workflow refs, resolved child source revisions, destination/namespace, typed list/object handoffs, dependsOn/inputRefs, and lifecycle. Avoid requiring the plugin at runtime. Add a bounded six-child composition: one IaCStackComposition, exactly the intended child set, aggregate state non-ready whenever any required child is blocked or not yet observed; recover and converge without duplicates. Include authorized/unauthorized namespace-scoped human submission, approved GitOps/portal service identity, and unchanged direct IaCStack in the matrix.
- [ ] **Release:** use normal repository maintainers (qualify, design, implement, qualify/test, release) and existing generic public GitHub Actions release workflow; no extra gate or paid private runner created merely by this roadmap. Publish only after real evidence for the candidate and ordinary maintainer approval. Keep v0.8.7 release remediation independent.

### Definition of success

A squad can request a capability or composed Golden Path through Backstage or another IDP, yielding one clear IaCStackComposition manifest (also usable directly via Kubernetes/GitOps). No knowledge of the technical implementation or hand-authoring of the children is required. The platform defines the reusable template and only exposes appropriate parameters. The new reconciler creates the equivalent ordinary IaCStack resources, then reports their actual lifecycle and governance. A platform engineer can continue to use the current technical API unchanged. No second product, executor or mandatory portal is introduced.

## Non-goals for v0.9.0

- A separate Catalog product, independent execution engine, orchestration language, new cloud-specific resource model or arbitrary code evaluator.
- Replacing Argo CD/GitOps or native deployment tools; the intent layer composes infrastructure only.
- Forced migration of current IaCStack CRs, arbitrary user-supplied repositories/workflows or external infrastructure access, or bypassing existing approval and policy.
- Moving all Backstage UI/host RBAC into the Controller, adding a mandatory Backstage dependency, or promising concurrent release of every portal integration.

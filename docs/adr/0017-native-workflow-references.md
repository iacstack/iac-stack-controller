# ADR 0017 — Use native definitions by name

> v0.7 design. [ADR 0020](0020-authorized-execution-profiles.md) specifies precedence and publication controls. [ADR 0021](0021-tekton-contract-roles.md) extends the Tekton profile.

Status: Accepted for v0.7 development. Qualification pending. Supersedes the [registry proposal](0015-opt-in-workflow-registry.md).

## Context

A platform engineer can install a controller once. Creating a second logical alias for every WorkflowTemplate or Pipeline adds a deployment dependency and risks replacing other list entries. A second API for these same names would require conflict handling, discovery, admission and status synchronization.

## Decision

Use the engine API as the catalog. In a namespace enrolled in `nativeWorkflows`, set `spec.workflowRef.name` to the exact name of a namespaced Argo WorkflowTemplate or Tekton Pipeline. A Workflow or PipelineRun represents a single attempt. The stack never adopts a pre-existing run by name.

The platform configures one fixed engine, execution namespace and runner account per stack namespace. Argo is the default. An optional profile can supply Argo parameter mappings and the existing immutable check profile. Static integrations remain supported and take precedence for existing names. Use `workflows: []` for a native-only installation. In that mode the name is required. There is no search across engines or namespaces. Removing a static alias in a mixed installation could expose a native template with the same name. Audit these collisions and quiesce affected stacks before changing modes.

Users apply the native template once and reference it by name. No alias, Helm update, new CRD, admission webhook or controller restart is needed to add another template that fits the same profile. Maintain the seven v0.6 CRDs. List or describe definitions using the engine's RBAC. Discovery does not imply authority to submit, approve or claim.

## Trust and identity

Only trusted publishers may write templates, pipelines or native run objects. Use a dedicated execution namespace. Every compatible definition in it can be selected by stack authors in the associated scope. Before sharing a namespace, configure external admission for allowed names, input keys, image sources and other organizational policy. Protect legacy aliases too. A malicious template author can exfiltrate credentials or bypass the runner. The controller verifies the execution contract and its own technical authorization boundaries. It does not interpret arbitrary programs to prove them safe.

For new attempts compare the watch cache with a fresh API read. Reject missing objects, stale revisions, account changes and unsupported contracts. Record the definition UID, effective spec digest, runner UID, stack namespace, mappings and integration in the reservation. Submit a self-contained copy as the native run. No template lookup by the runner may replace the implementation after review. Argo needs a single intent parameter, the configured service account and local steps. Its controller can materialize empty metadata, inputs, outputs, resources, step arguments, PVC status and an empty container name. Ignore only those empty defaults. Keep meaningful empty structures such as a suspend step. Tekton keeps the existing verified inline task profile.

On restart reconstruct the adapter from the installation profile and saved binding. Verify the original account and integration, native UID, intent and inline spec before processing an active gate. A deleted or edited definition cannot redirect an existing execution. A missing definition blocks new work, including destroy. It never initiates destruction. Loss between reservation and submission requires restoration of the exact binding or safe operator recovery. A changed effective target after a successful run triggers convergence. Separate operational changes are covered by [ADR 0016](0016-execution-intent-separation.md).

## Validation and rollback

Test missing definitions, valid references without controller restart, stale cache, account mismatch, namespace isolation, static compatibility, template edits during review, loss of the original template and engine retention. Rehearse approval, denial, technical claim and missing logs. Before a downgrade drain active work, disable read-only scheduling and convert all native references to supported static registrations. Preserve current CRDs and external state. A profile change is a platform operation.

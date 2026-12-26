# ADR 0015 — Evaluate an opt-in workflow registry independent of Helm upgrades

- Status: Superseded by [ADR 0017](0017-native-workflow-references.md). The original proposal below is kept for context.
- Context: v0.6.0 static Helm catalog; see [ADR 0002](0002-contract-and-registered-integrations.md) and [chart guide](../../charts/iacstack-controller/README.md).

## Problem

Adding a workflow alias currently changes the deployed controller configuration, and a partial replacement list can remove other aliases. Iterative testing should not require restarting the controller or replacing a catalog. Production must retain auditable platform governance.

## Options

- Preserve Helm-only registration: compatible and easy to audit, but tightly couples alias lifecycle to controller rollout.
- Separate ConfigMap with watch/reload: comparatively small implementation, but weaker schema and object status.
- Dedicated Kubernetes API with typed registration, validation, status and scoped access: preferable for review, but adds API and migration/security obligations.

## Proposed direction

Keep static registration as the compatible default. Evaluate an explicitly enabled declarative registry with a watch, atomic snapshots, readiness conditions and clear status on invalid entries. GitOps can govern either mechanism. If static and dynamic coexist, reject alias collisions deterministically; do not silently override an existing alias. Do not announce a CRD name, schema or command until accepted.

Preserve engine, namespace binding, approved execution identity, template/pipeline reference, contract capabilities and mappings. Apply least-privilege RBAC and admission boundaries to registration; namespace scope alone cannot authorize arbitrary native templates or ServiceAccounts. Do not let updates or deletion rebind an existing execution, plan, decision or technical claim. Removing an alias must not implicitly destroy resources. Define how existing stacks report unavailable registration and how drift/retries recover.

## Decision still needed

Prefer one optional namespaced source alongside the static catalog. A registry-only installation would use no static aliases if the platform allows it. Reject collisions and ambiguous defaults. Validate engine and parameter mappings, template revision, namespace and ServiceAccount against platform policy before atomically admitting an entry. Report the observed generation and availability of each entry. On cache loss, deny new dynamic dispatch. A saved binding must remain verifiable to continue an existing attempt. Quiesce users of a dynamic alias before reverting to static configuration. Removal leaves dependent definitions blocked until a permitted binding is restored.

An API, its scope, admission controls and migration need explicit maintainer approval. Discovery would expose only authorized aliases and capabilities. No new registry resource, Helm mode or catalog command is shipped by this proposal.

## Validation and compatibility

Review schema and resolver scope, namespace policy, allowlists, cache availability and leader changes. Test no-restart create/update/delete, conflict, invalid references, unauthorized registration, changes during plan/approval/apply, recovery from restart, existing static values, upgrade/rollback and deletion while active. Record migration and final decision before implementing. The CLI and portals may discover the same authorized catalog; they are not separate sources of truth.

Related: [ADR 0002](0002-contract-and-registered-integrations.md), [ADR 0003](0003-execution-identity-and-claim.md), [ADR 0011](0011-consumer-boundaries.md).

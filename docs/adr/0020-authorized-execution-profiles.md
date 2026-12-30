# ADR 0020 — Authorize native execution profiles alongside static aliases

**Accepted.** v0.7 design. Qualification pending. Complements [ADR 0017](0017-native-workflow-references.md). Supersedes only the universal alias requirement in [ADR 0002](0002-contract-and-registered-integrations.md) and [ADR 0008](0008-execution-engine-adapters.md). All other registration and trust requirements stand.

## Context and alternatives

A static alias pins the execution placement and authority, but a catalog update requires a controller rollout. A second catalog CRD would duplicate native engine resources. Unrestricted lookup by name would let a consumer cross namespaces or choose an unexpected identity.

## Decision

The platform may authorize one native execution profile per stack namespace. It fixes the engine, execution namespace, ServiceAccount, mappings and capabilities. Existing static aliases take precedence, even when invalid or unavailable. A failed lookup never searches another namespace, engine or same-name definition. Without a native profile keep the static defaults. Native-only installations require an explicit name.

Restrict template publishers, native run creators, Pod execution and access to state, credentials and approval evidence. Admission policy must limit selectable names, images, source locations and inputs for each tenant. Reading a catalog grants no right to execute. A shared execution namespace is safe only to the extent that its publishers and admission boundary are trusted.

## Consequences and validation

Compare cache and live definition, authorize the current revision and freeze definition and runner identities. Restore the attempt binding on restart. Template replacement may require convergence of new work. Removal blocks new starts, including destroy, until a compatible binding exists. It never initiates teardown or moves state. Audit collisions and drain before removing aliases. Restore compatible static bindings before reverting.

Test missing, stale and replaced objects, collisions with an invalid static binding, cross-namespace denial, substituted ServiceAccount, edits during approval and recovery. See [RFC 009](../design/rfc-009-execution-identity-and-native-inputs.md) and [RFC 007](../design/rfc-007-tekton-engine.md).

[ADR 0031](0031-native-argo-install.md) partially supersedes exact-only scope selection for new installations. Static precedence and the single effective trust boundary still apply.

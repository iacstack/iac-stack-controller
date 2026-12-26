# ADR 0021 — Bind Tekton evidence independently of Pipeline topology

**Accepted.** v0.7 design. Tekton remains experimental and opt-in. Qualification pending.

## Context and alternatives

The literal profile identifies producers by fixed task names. Renaming tasks in a fixed graph would still prevent the platform from composing its own policy stages, parallel checks and notifications. Guessing roles from output names or mutable metadata would permit ambiguous evidence.

## Decision

Follow [RFC 010](../design/rfc-010-tekton-task-roles.md). The trusted publisher owns the graph. Identify each contractual producer by a literal role in the admitted Pipeline spec. Resolve it again on the actual child of the frozen PipelineRun. Leave auxiliary tasks unmarked. They may use native branching, parallelism, matrix, idempotent retries and final notifications under platform policy. They cannot substitute for evidence.

Keep an independent legacy path for unmarked definitions. A malformed marked definition fails closed. A verified Allow needs no human gate. RequireApproval needs the exact delivered approval and live gate proof. For a marked write, wait for the matching active apply TaskRun before granting. Require claim, native completion and a verified functional result.

## Consequences and validation

The adapter, gate reconciler, approval delivery, CLI and retained history must use the same mapping and bounded role identities. A parent digest covers an auxiliary reference, not the content it resolves. The publisher must protect dependencies, credentials and writers. A claim binds an attempt and PipelineRun and does not attest which TaskRun called the API.

Test the legacy profile, expanded graphs, skipped gates, duplicate roles, replaced children, auxiliary results, scope changes, expiry, cancellation, restart and failure of a notification after claim. Never repeat infrastructure mutation to retry a notification.

See [adapter boundary](0008-execution-engine-adapters.md), [attempt identity](0003-execution-identity-and-claim.md), [approval](0004-policy-and-human-approval.md), [native references](0017-native-workflow-references.md), [lifecycle](0019-lifecycle-invariants.md) and [profiles](0020-authorized-execution-profiles.md).

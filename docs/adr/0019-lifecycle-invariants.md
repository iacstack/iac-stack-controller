# ADR 0019 — Explicit lifecycle invariants and typed decision inputs

**Accepted.** v0.7 design. Qualification pending.

## Context and alternatives

A schedule edit advances Kubernetes generation. A RunRequest can replace part of the base configuration for one operation. Comparing only generation would invalidate a reviewed plan after a timer edit. Comparing only the base definition could authorize a different attempt. Readers of unstructured objects also need to distinguish a valid zero, absence and invalid data.

Replacing the entire status model in one migration risks losing unknown fields. Persisting a second state machine would introduce competing writers. Keeping separate interpretations at each decision point risks different answers from the observer and the authorizer.

## Decision

Use the [RFC 009 transitions](../design/rfc-009-execution-identity-and-native-inputs.md#decisions) to constrain existing handlers. Read attempt identity, closure, proof of convergence and eligibility for grant or claim through narrow typed projections. Reuse the execution and API types. Validate opaque JSON without inferring tool semantics. Inconsistent evidence prevents authorization and produces an unknown observation where the contract permits one.

Decide at most one control transition from each observation. Keep I/O and conditional writes in the reconciler. Compare the current resource version, preserve unrelated fields and reread after conflicts. Use one rule for generation compatibility. Evaluate freshness of individual conditions independently. A cached label, metric or CLI result cannot authorize a write.

## Consequences and validation

An active claim takes priority over new dispatch. Matching base intent cannot transfer authorization to another attempt. Preserve reviewed identity across an operational edit only with sufficient proof. Check old and malformed snapshots, explicit zero and false, competing updates, leader restart, a gate across a schedule edit, changed source, stale status and an interrupted write. Verify that unknown fields survive and no duplicate mutation occurs.

This refines [execution identity](0016-execution-intent-separation.md) and [native JSON](0018-native-json-inputs.md). The [claim](0003-execution-identity-and-claim.md), [approval](0004-policy-and-human-approval.md), [request](0005-continuous-and-individual-requests.md), [window](0006-drift-remediation-windows.md), [retry](0007-manual-retry-and-closure.md), [check](0009-dependency-impact-and-isolated-checks.md) and [observability](0010-observability.md) boundaries still apply.

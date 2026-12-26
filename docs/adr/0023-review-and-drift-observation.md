# ADR 0023 · Review and drift observation

Accepted · 2026-12-25 · Design decision. Runtime validation pending.

## Context and alternatives

A scheduling edit changes generation. A condition timestamp cannot establish drift duration.

## Decision, consequences and validation

Keep optional reviewBinding and driftObservation v1 under the existing status owner. Compare frozen identity, live revision and time. Incomplete or interrupted evidence cannot authorize action or establish continuous coverage. Exercise schedule edits, expiry, replacement and missing checks.

[Design](../design/rfc-011-consumer-compatibility.md) · Related decisions [0003](0003-execution-identity-and-claim.md), [0004](0004-policy-and-human-approval.md), [0005](0005-continuous-and-individual-requests.md), [0006](0006-drift-remediation-windows.md), [0007](0007-manual-retry-and-closure.md), [0009](0009-dependency-impact-and-isolated-checks.md), [0010](0010-observability.md), [0011](0011-consumer-boundaries.md), [0019](0019-lifecycle-invariants.md)

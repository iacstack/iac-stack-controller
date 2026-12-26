# ADR 0025 · External target ownership

Accepted · 2026-12-25 · Design decision. Runtime validation pending.

## Context and alternatives

Per-stack serialization cannot exclude a second namespace writing the same backend. An internal lock would need independent recovery.

## Decision, consequences and validation

Assign one writer per physical target. Require backend locking or externally fenced leases. Compare two namespaces sharing a target with an expired owner. Stop on uncertainty, inspect state and receipts before any new decision. No internal lock or state migration.

[Design](../design/rfc-011-consumer-compatibility.md) · Related decisions [0003](0003-execution-identity-and-claim.md), [0007](0007-manual-retry-and-closure.md), [0019](0019-lifecycle-invariants.md)

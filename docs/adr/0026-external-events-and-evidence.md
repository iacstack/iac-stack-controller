# ADR 0026 · External events and evidence

Accepted · 2026-12-25 · Design decision. Runtime validation pending.

## Context and alternatives

A webhook or audit database inside reconciliation would expand privileges and couple availability.

## Decision, consequences and validation

Keep authenticated mapping, receipts and audit export outside the manager. Deduplicate per target and source, record gaps, retry only export and test destination outage and expiry. Never repeat an uncertain effect to repair telemetry.

[Design](../design/rfc-011-consumer-compatibility.md) · Related decisions [0001](0001-kubernetes-native-lifecycle.md), [0009](0009-dependency-impact-and-isolated-checks.md), [0010](0010-observability.md)

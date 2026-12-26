# ADR 0027 · Independent consumer rollout

Accepted · 2026-12-25 · Design decision. Runtime validation pending.

## Context and alternatives

Coordinated deployment would require optional clients on every installation.

## Decision, consequences and validation

Install one engine independently. Inventory exact reader and writer pins per destination. Upgrade readers first. Test old and absent clients separately, drain pending work and preserve typed data on rollback. Distribution requires separate artifact evidence.

[Design](../design/rfc-011-consumer-compatibility.md) · Related decisions [0011](0011-consumer-boundaries.md), [0012](0012-release-provenance-and-documentation.md), [0013](0013-apache-licensing-and-third-party-obligations.md), [0014](0014-controller-delivery-cycle.md)

# ADR 0022 · Consumer conformance bundle

Accepted · 2026-12-25 · Design decision. Runtime validation pending.

## Context and alternatives

Language-specific decoders can disagree about types. A shared runtime SDK would force coupled releases.

## Decision, consequences and validation

Pin audited data, expected observations and checksums at one Controller revision. Preserve v1alpha1, omitted inputs, native types and the request envelope. Reject drift in the fixture set and distinguish scenario descriptions from executed proofs.

[Design](../design/rfc-011-consumer-compatibility.md) · Related decisions [0002](0002-contract-and-registered-integrations.md), [0011](0011-consumer-boundaries.md), [0016](0016-execution-intent-separation.md), [0017](0017-native-workflow-references.md), [0018](0018-native-json-inputs.md), [0019](0019-lifecycle-invariants.md), [0020](0020-authorized-execution-profiles.md)

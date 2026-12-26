# ADR 0024 · Workflow conformance and recipes

Accepted · 2026-12-25 · Design decision. Runtime validation pending.

## Context and alternatives

Fixed graphs would constrain auxiliary analysis and third-party automation.

## Decision, consequences and validation

Validate native profiles and unique evidence producers. Ignore extra result values while refusing duplicate names. Keep legacy and marked contracts separate. Validate offline without executing user code and verify effects independently per engine.

[Design](../design/rfc-011-consumer-compatibility.md) · Related decisions [0001](0001-kubernetes-native-lifecycle.md), [0008](0008-execution-engine-adapters.md), [0017](0017-native-workflow-references.md), [0020](0020-authorized-execution-profiles.md), [0021](0021-tekton-contract-roles.md)

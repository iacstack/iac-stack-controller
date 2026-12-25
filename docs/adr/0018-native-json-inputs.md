# ADR 0018 — Preserve native JSON inputs in the existing intent

> v0.7 design. [RFC 009](../design/rfc-009-execution-identity-and-native-inputs.md) specifies the wire limits and downgrade checks. [ADR 0019](0019-lifecycle-invariants.md) covers decisions using this data.

Accepted for v0.7 development. Qualification and publication pending.

## Context and alternatives

Stacks can select different tools through trusted workflows. Encoding every collection as a string makes a runner guess whether to decode it. Converting existing text would change values such as `"001"` and `"false"`. A second typed field would create two possible sources for the same name and require precedence rules in authorization, audit and retry. Tool-specific CRDs would couple the controller to the runner's variable schema.

## Decision

Keep `iacstack.io/v1alpha1` and the seven existing resources. A stack supplies one JSON object in `spec.inputs`. Omission means an empty object. The controller sends exactly one effective `intent.inputs` object through the existing JSON envelope, including `{}` when no inputs were declared. Both execution adapters preserve the types. Strings stay strings, including strings containing JSON syntax. Use native booleans, numbers, arrays and objects only with compatible consumers.

Bound the object to 32 top-level names, eight levels of nesting, 256 Unicode characters per string value and 32 KiB of canonical JSON. Each top-level value starts at depth 1. Measure bytes using the compact Go `encoding/json` serialization after decoding, including JSON escaping. Reject `null` anywhere, including as the whole field. Use finite binary64 fractions and integers within ±(2⁵³ − 1). Avoid negative zero. Treat `1` and `1.0` as equal. Keep identifiers and exact decimal representations as strings when precision matters. Object key order is immaterial and array order matters. For compatibility, a string-only map may exceed 32 KiB after JSON escaping if the entire request still fits the original 64 KiB limit.

A RunRequest can replace an existing, explicitly allowed top-level name only with the same JSON type. Require exact membership in `enum` for non-string values. String rules retain whole-value RE2 and optional `maxLength`. Replace an entire object or array. Never interpret keys as paths or merge nested values. Count up to 8192 bytes across all overrides. Count every top-level name in UTF-8. For each value add its literal UTF-8 bytes without quotes for strings or its canonical JSON bytes for other types. Check the effective input bounds as well. Reject the entire invalid request before reservation. Preserve the original base, effective values and request identity through retries as specified by [ADR 0016](0016-execution-intent-separation.md).

## Responsibilities and compatibility

The CRD preserves opaque JSON and keeps the RunRequest spec immutable through CEL. Before reservation, the controller validates the representation, override names, existence of base keys and permitted substitutions. Successful API storage cannot establish this. The trusted workflow validates the target, business schema, tool variables and credentials. Human approval, policy, review digest and technical claim keep their separate responsibilities. Treat untrusted input as data, never executable expressions or command fragments. Keep secrets out of definitions, requests, snapshots, log messages and plans.

Upgrade the seven CRDs in place and align the controller, plugin, integrations and runners before permitting native values. Block these writes during mixed-version operation. Existing all-string definitions need no type inference or mass conversion. Older clients decoding a map of strings may fail even on retained terminal records. Freeze writers, back up and check all definitions, allowed values, requests and status snapshots before any rollback. Recover forward if any non-string value remains or evidence is incomplete. See the [upgrade procedure](../../website/content/docs/operations/helm-lifecycle.md).

## Validation criteria

Compare string-only intent compatibility and run mixed scalar, array and object inputs through both adapters and the execution CLI. Check equality under object reordering and numeric normalization, distinction from quoted values, array ordering, byte and depth boundaries, nested null, unsafe integers, stale bindings and retry snapshots. Reject an unlisted nested change, lost field, type switch, duplicate key across flags or oversized request without exposing values. Demonstrate the downgrade guard on pending and terminal records and retained snapshots. These checks are acceptance targets.

[API](../api-reference.md#native-json-inputs) · [Execution](../iacstack-execution-contract.md) · [RunRequest](../run-request-api.md)

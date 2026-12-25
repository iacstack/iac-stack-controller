# RFC 009 — Execution identity and native inputs

**Accepted design for the v0.7 candidate. Qualification pending.** This refines [individual operations](rfc-003-ondemand-overrides.md), [periodic remediation](rfc-005-change-windows.md) and [isolated checks](rfc-008-dependency-impact.md). See [ADR 0019](../adr/0019-lifecycle-invariants.md) and [ADR 0020](../adr/0020-authorized-execution-profiles.md).

## Four different comparisons

| Question | Evidence | Invalid shortcut |
| --- | --- | --- |
| Has the definition changed? | Frozen base specification, definition digest, live stack UID, revision, deletion, target and integration checks | Generation alone |
| Has that base already converged? | Prior confirmed base hash, sequence and reason, with compatible source, target and integration | A successful individual operation |
| What did the runner receive? | Effective operation, original generation, typed inputs, source revision and optional RunRequest identity in the existing envelope | Recomputing a reviewed hash against today's generation |
| Which attempt may act? | Stack namespace and UID, sequence, attempt, trigger and origin, request UID if applicable, integration snapshot, native GVK, namespace, name and observed parent and child UIDs | Looking up a replacement object by name |

These are comparisons, not four new API fields. [DefinitionDigest](../../internal/execution/definition.go) removes only `driftCheckInterval`, `driftCheckSchedule`, `driftCheckMode` and `retryPolicy` from reconciliation and normalizes implicit Continuous. Other fields, including future safety controls, stay protected. A comparison also needs matching revision, lifecycle, integration, source and binding. Keep the wire intent frozen. [sameDefinition](../../internal/controller/model.go) checks `MatchesGeneration` and compares a copy of the frozen base with only its generation adjusted. A legacy record without a digest can match an unchanged generation. Do not infer equivalence after a generation change, rewrite all records or schedule a mass reconciliation to migrate the hash.

## Decisions

The existing reconciler observes one current state, chooses at most one control transition and conditionally persists it. The following descriptions do not add status enums or another queue. Preserve the current coalescing slot, ordering, backlog, expiry and origin rules.

| Observation | Required action and failure behavior |
| --- | --- |
| No active attempt | Honor suspension, dependencies, lifecycle and base work that must precede an individual request. Retain never implies destroy. Continuous selects eligible work. OnDemand waits for an admissible operation. |
| Reservation | Recheck UID, generation, revision, effective permission and binding. Compare resourceVersion to reserve one sequence. Reread on conflict. Submit idempotently and recover only the exact native identity. Once observed, its UID is fixed. |
| Before claim | Observe the native parent and children. Timer or retry edits preserve a valid pending attempt. A real intent change, suspension or lost dependency invalidates authorization. Request cancellation when safe. An integration without a handshake cannot prove no effect solely from the absence of claim. |
| Plan and policy | Validate identity, source pin, target binding and plan evidence. Deny blocks. NoChanges requires a compatible operation without claim. Allow can proceed to technical checks. RequireApproval needs a bound, unexpired decision. |
| Periodic window | Evaluate only periodic repair and retries of that origin. Deny prevails. Recheck at wait, grant and acceptance. Observe outside the window where supported. A deferred attempt may close unclaimed and require a fresh review later. Explicit operations retain their own governance. |
| Short-lived grant | Reread the evidence, accepted decision, target, dependencies, time and eligibility. Match token, authorization and claim UID when committing stack status. Expiry, revocation, conflict or missing proof cannot authorize a start. Kubernetes does not provide a transaction across these objects. |
| Effective claim | The runner verifies the saved bytes, target and lock before one authorized write. Closing the window, disabling the timer or editing retries cannot cancel an effective claim. Observe its outcome before reassessing current work. |
| Confirmed outcome | Require compatible native completion, functional evidence, operation, binding and any required claim. Base Verified can establish convergence. A no-op, a proven pre-claim failure or equivalent verified apply may preserve prior base evidence. Changed overrides applied in Continuous need reconvergence. An individual receipt alone never advances the global base observation. |
| Failure or lost evidence | Distinguish not started, active, confirmed closure and an observation ending without proof. Never synthesize `finishedAt`. Inspect a possible partial write and its lock. Do not replay on timeout or reopen terminal requests. Eligible retries require a fresh reservation, provenance, snapshot, UID and permission checks. |
| Scheduled ReadOnly | Reuse the existing schedule and isolated CheckRequest with a current ready base, compatible checker and available queue. Switching to ReadOnly invalidates an unclaimed periodic grant. A stale or failed check does not clear drift or fall back to Apply. |

On restart observe reserved work first. Current Conditions and `status.observedGeneration` are required for fresh fleet observations even if a reviewed execution still carries its earlier generation. When freshness returns, rebind the same verified UID and approval wait start where valid. Status, cached metrics and discovery never substitute for the write-time checks.

## Values and replacements

This `spec` fragment is data for a workflow that understands these fields.

```yaml
inputs:
  label: "007"
  enabled: false
  replicas: 0
  settings:
    ports: [443, 8443]
    tags: {tier: demo}
allowedOverrides:
  replicas:
    enum: [0, 2]
```

Keep `iacstack.io/v1alpha1` and seven CRDs. Preserve opaque JSON only for input values, runtime overrides and enum items. CEL keeps the request spec immutable. The controller checks opaque names, types, membership and bounds before reservation. The two adapters carry a single `intent.inputs` object. Tekton's string parameter `intent` carries the serialized envelope once. Omission yields `{}`. Empty arrays and objects remain distinct. Never decode a string again just because it resembles JSON.

The [validator](../../api/v1alpha1/inputs.go) allows 32 top-level names and eight levels starting at one for each top-level value. A string value has at most 256 Unicode characters. Reject null at every depth and negative floating-point zero. Keep finite binary64 values within ±(2⁵³ − 1). Use strings for exact decimal values. In canonical JSON `1` equals `1.0`, `"1"` differs, object order is immaterial and array order matters. Measure the compact encoded input object after escaping. The 32 KiB limit allows only a legacy all-string exception within the original 64 KiB request ceiling.

`--input` supplies literal text. `--input-json` supplies one strict JSON value. Reject duplicates across flags, protected names, undeclared keys and type changes. Non-string replacement requires an exact enum match. Only strings can use whole-value pattern and maxLength. Replace the entire top-level value on a copy, preserving siblings and the base. Across all overrides charge each top-level name in UTF-8 plus the literal UTF-8 bytes of string values or canonical JSON bytes of other values. Limit the sum to 8192 and validate the resulting object too. One invalid entry rejects the request. Diagnostics may identify a valid non-sensitive key, never its value.

The workflow validates its own domain and chooses a narrow projection into a private `variables.tfvars.json` or a JSON file for Ansible extra vars. Reject unexpected fields, interpreter expressions and connection or credential overrides. Never interpolate input into executable code. [Runner examples](../iacstack-execution-contract.md#inputs-json-da-tentativa) illustrate the boundary. They do not establish Ansible qualification.

## Upgrade and reversibility

Freeze incompatible writers, inventory resources by namespace and UID, back up definitions, receipts, retained attempts and state, and drain pending work. Update CRDs in place before admitting typed values. Align readers, controllers, publishers, templates and runners. Use admission or a write freeze while versions differ. No alternate field, coercion flag or automatic protocol negotiation exists.

Before a string-only rollback, follow the [complete inventory procedure](../../website/content/docs/operations/helm-lifecycle.md#legacy-inputs). The [offline checker](../../tests/acceptance/check_legacy_inputs.py) reads definitions, enums, requests and current, base and deletion snapshots. It cannot prove the caller could list every namespace. Stop on incomplete input or a retained incompatible value, even in a terminal request. Restore compatible static registrations, literal Tekton definitions and safe schedules while preserving bindings. If compatibility is uncertain, recover forward. Never drop state, records or schema fields to force a downgrade.

## Acceptance criteria

Exercise the real API server, immutable round trips, representative typed and string-only values in both adapters, order and type changes, edited schedules across review and restart, pre-claim failure and uncertain interrupted writes. Verify target state, lock and claim independently of native success. Rehearse unchanged legacy attempts, failed downgrade checks and permitted rollback using the exact packages. Historical evidence alone cannot qualify the new contract.

# Individual run-request API contract

In v0.8.5, `IaCStackRunRequest` tracks a single operation with optional typed replacements. The `IaCStackReconcileRequest` slot remains separate. Controller, CRDs and runner CLI must be compatible; installing a CRD alone is not execution support. Start with the [local Day-2 example](../examples/day2-ondemand/README.md); this page specifies the operational boundaries.

## Definition and inputs

`spec.reconciliation.mode` accepts `Continuous` (default/absent, existing behavior) and `OnDemand`. OnDemand rejects interval/cron drift schedules, `lifecycle.destroy: true` and `deletionPolicy: Destroy`; deletion retains managed infrastructure. Creating or editing an OnDemand definition does not run it; an eligible explicit request is required. A valid authorization-enabled definition reports `Idle` / `OnDemandIdle` while waiting. Suspension still prevents admission. Idle does not mean Verified, no changes or no drift.

`spec.allowedOverrides` maps **existing top-level input names** to constraints. Absence denies all overrides. A string rule requires `enum`, a nonempty RE2 `pattern` matching the entire value, or both. Both apply when present. Optional `maxLength` only narrows a string constraint. Other types require `enum` alone. Invalid expressions fail closed.

```yaml
inputs:
  instance_id: local-a
  operation: verify
allowedOverrides:
  instance_id:
    pattern: 'local-[a-z]+'
    maxLength: 32
  operation:
    enum: [install, verify]
```

These are data constraints, not permissions on a target. A trusted workflow still validates domain membership, policy, approval, authorization and claim as applicable. Do not expose credential, code/revision, backend/state, workflow, policy, command or destructive-operation settings through inputs. No inputs or overrides may contain secrets.

| Boundary | Limit |
| --- | --- |
| Override names | 1–64 ASCII characters, `[A-Za-z][A-Za-z0-9_]*` |
| Rules or override entries | At most 32 |
| Override value | Same JSON type as the base. Strings up to 256 Unicode characters without controls. |
| Enum | 1–16 distinct JSON values of the declared type |
| Pattern | 1–128 characters, bounded RE2 expression |
| Entire runtime override key/value payload | Count up to 8192 bytes across all overrides. Count every top-level name in UTF-8. For each value add its literal UTF-8 bytes without quotes for strings or its canonical JSON bytes for other types. |

The [base input limits](api-reference.md#native-json-inputs) apply to the effective object after substitution. Never use `null` to delete a field. Do not mutate stored defaults.

## Typed replacements

Version 0.8.5 accepts `--input KEY=VALUE` as text and `--input-json KEY=JSON` as a JSON value. Quote the whole argument in Bash. Use each key once across both flags. For example, `--input replicas=2` submits the string `"2"`. Only `--input-json replicas=2` submits a number.

Use this fragment only on a disposable `sizing-demo` stack with a trusted workflow that accepts both fields. Submitting the request can start an operation.

```yaml
spec:
  inputs:
    operation: verify
    sizing: {cpu: 0.5, memory: 512}
  allowedOverrides:
    operation:
      enum: [verify, test]
    sizing:
      enum:
        - {cpu: 0.5, memory: 512}
        - {cpu: 1, memory: 1024}
```

```bash
kubectl iacstack run sizing-demo -n lab --name test-sizing-01 \
  --input operation=test --input-json 'sizing={"cpu":1,"memory":1024}'
kubectl iacstack request test-sizing-01 -n lab
```

Each key must already exist and be explicitly allowed. Preserve its JSON type. Non-string inputs require an exact `enum` match. Replacing `sizing` with just `{"cpu":1}` fails because neither choice matches. There is no nested merge or path syntax. Object key order is irrelevant, array order matters and `1.0` equals `1`. A missing rule, type change, forbidden key or invalid value invalidates the entire request. Inspect the request reason without logging values. Retry retains the frozen inputs. A new request with omitted overrides uses the declared base.

## Immutable request and preconditions

`IaCStackRunRequest` is namespaced, with an immutable `spec`. It binds `stackRef.name`, `uid` and required positive `generation` to a stack in its **own namespace**. `stackRef.revisionAnnotation` is an exact precondition on `iacstack.io/revision`: absent/default empty means the empty annotation, never any revision. A change to the definition or annotation before reservation rejects the old request. Unknown or stale bindings do not redirect to a replacement stack.

A complete request shape is:

Use Controller, CLI and CRDs v0.9.1 for this manifest. On 0.8.5 keep `iacstack.io/v1alpha1`.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStackRunRequest
metadata:
  name: install-a
  namespace: day2-operations
spec:
  stackRef:
    name: local-day2
    uid: REPLACE_WITH_CURRENT_STACK_UID
    generation: 1                 # Replace with the observed generation.
    revisionAnnotation: ""        # Exact current annotation; empty is not a wildcard.
  runtimeOverrides:
    instance_id: local-a
    operation: install
```

The named stack and integration must already exist. Prefer `kubectl iacstack run` below to capture preconditions using the same identity that submits the request. A hand-written manifest must use the actual UID, generation and exact revision annotation, then `kubectl create --validate=strict -f request.yaml`; do not apply a mutable event record.

`runtimeOverrides` is an optional object of typed replacements. The controller validates every preserved key against the declared allowlist and all value constraints before reserving. Any invalid entry rejects the entire request. `AlreadyExists` is not proof that a duplicate event had the same payload: the submitting integration must compare the immutable spec. Use stable event names without secrets. Deduplication lasts while the record exists; deleting and recreating a name produces a new UID and requires integration-level deduplication.

Use Kubernetes strict field validation for creation (`kubectl create --validate=strict` or `fieldValidation=Strict`). Kubernetes otherwise prunes unknown structured object fields. This API does not claim universal rejection of unknown top-level fields without that route. Override-map entries are preserved for explicit controller validation; a new key cannot become an arbitrary stack-field patch.

## Status and reservation

Individual requests require a registered integration with `contract.authorization: true`, in either mode. A request never bypasses the technical claim boundary. Individual-run runners use a matching CLI that understands the optional `intent.runRequest` envelope and set `IACSTACK_WORKFLOW_UID` from Argo `{{workflow.uid}}` before `authorization claim`; the claim compares this concrete UID with the observed attempt. Existing legacy envelopes keep their prior claim interface. Existing Continuous integrations without that handshake retain their previous behavior for legacy reconciliation. This external integration capability is validated by the controller, not the CRD.

The status subresource is controller-owned and contains no raw input values. It provides `observedGeneration`, `phase`, bounded `reason`/`message`, the pinned `stackRef`, `workflow` (name, namespace and observed UID), `sequence`/`attempt`, `baseIntentHash`, `overridesHash`, `intentHash` and known `acceptedAt`, `startedAt`, `finishedAt`. Unknown times/references remain absent. Request status is a controller-maintained projection of the Stack reservation, not an atomic multi-object read or a grant. Unknown or delayed fields remain unknown; a Workflow name without UID is not proof of its concrete identity. Basic readers need no access to Argo, artifacts or state.

| State | Interpretation |
| --- | --- |
| `Pending`, `WaitingForDependencies`, `WaitingForExecution` | No reservation yet; dependencies, suspension or an active execution can hold admission. |
| `Accepted` | The Stack CAS reserved this request; the Workflow may not exist or have a known UID yet. `RetryScheduled` also stays Accepted while retaining the frozen identity. |
| `Running` | The controller observed execution activity, including a possible policy/human wait. This is not permission to mutate. |
| `Succeeded`, `Failed`, `Cancelled` | Known operation result when bound to the recorded attempt. Inspect the reason and known finish time. |
| `Rejected`, `Expired` | No execution was reserved for this request. Invalid parameters/preconditions are Rejected; age expiry is Expired. |
| `Blocked` | Execution is blocked. Lost/replaced bindings can leave closure unknown and no finish timestamp; this state alone is not proof that cleanup is safe. |

The fixed queue boundary is **100 eligible unaccepted requests per stack**. An accepted active request is excluded. Requests are considered by server creation timestamp, name, then UID; excess eligible requests become `Rejected` / `BacklogLimit` with no Workflow, rather than disappearing. Unaccepted requests expire at age 24 hours as `Expired` / `RequestExpired`; acceptance is not a 24-hour execution deadline. Validation and observation are asynchronous, so elapsed wall time alone does not prove the controller has recorded expiration. There are no per-request queue/TTL knobs, global FIFO or throughput guarantees. Terminal retention is maintainer-controlled; the controller does not auto-delete records.

Acceptance reserves one logical execution identity with CAS on stack status. The attempt persists the base intent separately from effective inputs, request UID, override digest and effective intent digest. Partial status writes must converge to that same reservation. Retries retain the request identity and frozen inputs; a request in approval cannot be replaced by the next event. Request success is the operation's result, not proof of convergence of all base configuration after a partial operation. Its Stack attempt records `result: RunSucceeded` and condition `Idle` / reason `RunSucceeded`; the request retains its outcome reason, such as `Verified` or `NoChanges`. Individual requests do not promote top-level `resolvedSource`, `lastCheckTime`, `lastDriftTime`, `lastSuccessTime` or `driftPending`. Resolution and inputs remain in the bound attempt snapshot; absence of global convergence data stays unknown. No external exactly-once effect is promised; workflows must implement idempotency and safe recovery.

## Authorization and installation

The default chart and Kustomize grant the controller only `get/list/watch` on requests and `update` on request status, in the selected watch scope. They create **no generic requester role**. Creation initially belongs to maintainers. Before delegating it, use an effective target-authorizing boundary: isolated namespace containing only permitted targets, a trusted integration enforcing authenticated client scope, or a tested admission policy. Kubernetes RBAC `create` with `resourceNames` does not constrain which stack a new request references. Client-supplied actor/reason metadata does not authenticate an actor.

Install or explicitly upgrade `config/crd/run-request.yaml` alongside the existing CRDs. Helm does not automatically upgrade installed CRDs; their owner must apply the reviewed schemas in place before deploying a controller that watches the new resource. Preserve stack UID, state binding and key; keep the old reconcile-slot schema unchanged. Existing defaults remain two controller replicas with cluster-wide watch enabled; namespace-restricted installations receive only the corresponding Role grants.

## Validation boundary

CEL protects the immutable request spec. Opaque JSON requires controller validation of override names, matching base keys, types and constraints before reservation. Successful API storage does not imply valid overrides.

The contract tests check structure and installation parity. `TestEnvtestRunRequestSchemaAndRBAC` exercises the real API server's CEL constraints, immutable payload, status separation, strict unknown-field route and negative namespace/RBAC permissions. Runtime queue, reservation/recovery, governance and upgrade behavior require separate controller and Kind acceptance tests. Neither API admission nor request acceptance bypasses existing authorization/approval/claim checks.

## CLI submission and inspection

Install the matching standalone kubectl plugin before submitting a request.

```sh
kubectl iacstack run security-agent --name event-001 -n platform-ops \
  --input instance_id=local-a --input operation=install
kubectl iacstack request event-001 -n platform-ops -o json
kubectl iacstack requests -n platform-ops --stack security-agent --phase Running
```

`run` needs `get` on the target IaCStack and `create/get` on requests in that namespace; these permissions do not grant approvals or Workflow mutation. It reads the stack UID, generation and revision annotation using the current Kubernetes identity, then performs strict creation of the named immutable request. An existing name is idempotent only when its entire spec and preconditions match. A different payload is Conflict; nothing is patched or replaced. After an ambiguous transport error, the CLI reads that same name rather than creating a new identity. Keep the name stable while resolving uncertainty; use a new name only for a deliberately new operation. If it cannot confirm the outcome, inspect or retry the same name. A stack edit between the read and controller reservation invalidates the captured precondition; the CLI does not silently follow the newer revision.

`requests` supports `-A`, `--stack`, `--phase` and `-o json`; `request` reads one named object. These commands need only request read permissions, not stack, Argo, state or artifact access. Their output includes references, controller-observed state, bounded reason codes, known timestamps and digests. It excludes override values, free-form messages and client-declared actors. Before controller observation, the view shows Pending with `controllerObserved: false`; stale/future unknown phases are Unknown. Submitted/Pending never means accepted, approved or successfully executed.

`status STACK -o json` may add `execution.runRequest` only when the captured request reference matches the effective intent's request identity on the same stack attempt. It does not fetch or grant access to that request. The existing `request` field in the stack status response continues to describe the legacy reconcile slot. Exit codes retain their meanings: 0 for a valid response (including partial diagnostic data), 2 for invalid command options, 5 for operational/API failures. Forbidden remains distinct from NotFound; API error payloads are not printed by these commands.

### Deletion and unknown closure

Deleting a request is not an instantaneous cross-object revocation. Once reserved, its frozen Stack record owns the attempt. Before claim, the controller can acknowledge cancellation through that Stack CAS; if claim has already won, it follows the existing operation rather than starting another. Retain request records until their known operation has closed. A Blocked record caused by missing/replaced execution or lost binding preserves references and has no invented finish timestamp; investigate the held Stack reservation before recovery or retention cleanup. No automatic pruning is provided.

## Engineering validation record (pre-release snapshots)

The technical RFC records the evidence scope and remaining gates. In Kind, source `edbb4ca2e1f45be8806a6c0893b2b72da4aa0fb6` demonstrated separate request identities, frozen retry/defaults, fail-closed preconditions and claim UID, reservation recovery before Workflow creation, post-claim recovery, backlog 100 plus one accepted active request, explicit overflow rejection, bounded FIFO drain and administrative terminal-record deletion without a duplicate over 36 seconds. The actual 24-hour expiry was not observed live: exact 24h-1ns/24h boundaries were tested in a private frozen-source unit overlay. Long retention soak, exhaustive races and AWS behavior are not established by these cases. This is candidate engineering evidence, not a release or legal approval. See [RFC-003](design/rfc-003-ondemand-overrides.md#registro-da-candidata-2026-12-23).

## Delegated recovery on the development branch

Use [the separate immutable retry request](design/rfc-005-007-development.md#public-observations-and-retry) for an eligible technical failure. Do not resubmit an individual operation under another name to retry it. The original RunRequest remains terminal and its UID and authorized effective inputs stay bound to the new attempt. Follow the retry resource for the result.

## Development extensions

Check requests have their [own immutable API](design/rfc-008-dependency-impact.md). An Apply request cannot stand in for a read-only check. The [retry request](design/rfc-005-change-windows.md) preserves the original snapshot. A successful retry leaves the initial terminal request unchanged. Read `status.closure` independently of the phase, including Unknown when the execution is missing or the effect uncertain. Read the retry's own UID, sequence and native execution identity. Never assume a retained request implies retained pods or logs.

## Continuous convergence in v0.8.5

A request retains its immutable result. The controller can restore a previously proven Ready condition after a confirmed no-op or equivalent verified apply. The last check time still refers to the base. Changed inputs applied by the request require fresh reconciliation. A confirmed pre-claim failure stays visible without a redundant GitOps workflow when the base is known. Inspect a claimed failure with unknown outcome before any recovery. See [ADR 0016](adr/0016-execution-intent-separation.md).

The terminal request message and CLI `invalidKey` can identify one syntactically valid rejected key, never its value. For example, `event_source` contains the protected substring `source`. An allowlist cannot authorize protected names. The latest stack attempt can link to a request name and UID. Use `kubectl iacstack request NAME -n NS` with request read access to confirm the receipt and phase. The coalescing slot remains independent.

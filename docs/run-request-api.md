# Individual run-request API contract

This is the additive RFC-003 API foundation for the next candidate. It does not change the existing `IaCStackReconcileRequest` slot or represent a released v0.4.0 capability. The controller implementation and acceptance evidence determine which lifecycle guarantees are qualified; installing a CRD alone is not execution support.

## Definition and inputs

`spec.reconciliation.mode` accepts `Continuous` (default/absent, existing behavior) and `OnDemand`. OnDemand rejects interval/cron drift schedules, `lifecycle.destroy: true` and `deletionPolicy: Destroy`; deletion retains managed infrastructure. It waits for an explicit eligible request. It is separate from suspension and does not imply Verified, no changes or no drift before an execution.

`spec.allowedOverrides` is an optional map of **existing input names** to value constraints. Absence denies every override. Each rule requires a nonempty `enum`, a nonempty RE2 `pattern`, or both; both constraints apply when provided. `pattern` matches the entire value, not a substring. `maxLength` can further restrict the 256-character ceiling and is insufficient by itself. Invalid expressions fail validation in the controller, never fall back to an unconstrained value.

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
| Override value | At most 256 Unicode characters; no control characters |
| Enum | 1–16 unique strings, each at most 256 characters |
| Pattern | 1–128 characters, bounded RE2 expression |
| Entire runtime override key/value payload | At most 8192 UTF-8 bytes, checked by the controller |

Existing Continuous input validation remains compatible. New rules constrain overrides; they do not rewrite defaults or convert strings to shell arguments. The effective attempt inputs are a fresh copy of base inputs plus the permitted override values. A later request without overrides uses the base again.

## Immutable request and preconditions

`IaCStackRunRequest` is namespaced, with an immutable `spec`. It binds `stackRef.name`, `uid` and required positive `generation` to a stack in its **own namespace**. `stackRef.revisionAnnotation` is an exact precondition on `iacstack.io/revision`: absent/default empty means the empty annotation, never any revision. A change to the definition or annotation before reservation rejects the old request. Unknown or stale bindings do not redirect to a replacement stack.

`runtimeOverrides` is an optional map of strings. The controller validates every preserved key against the declared allowlist and all value constraints before reserving. Any invalid entry rejects the entire request. `AlreadyExists` is not proof that a duplicate event had the same payload: the submitting integration must compare the immutable spec. Use stable event names without secrets. Deduplication lasts while the record exists; deleting and recreating a name produces a new UID and requires integration-level deduplication.

Use Kubernetes strict field validation for creation (`kubectl create --validate=strict` or `fieldValidation=Strict`). Kubernetes otherwise prunes unknown structured object fields. This API does not claim universal rejection of unknown top-level fields without that route. Override-map entries are preserved for explicit controller validation; a new key cannot become an arbitrary stack-field patch.

## Status and reservation

Individual requests require a registered integration with `contract.authorization: true`, in either mode. A request never bypasses the technical claim boundary. Existing Continuous integrations without that handshake retain their previous behavior for legacy reconciliation. This external integration capability is validated by the controller, not the CRD.

The status subresource is controller-owned and contains no raw input values. It provides `observedGeneration`, `phase`, bounded `reason`/`message`, the pinned `stackRef`, `workflow` (name, namespace and observed UID), `sequence`/`attempt`, `baseIntentHash`, `overridesHash`, `intentHash` and known `acceptedAt`, `startedAt`, `finishedAt`. Unknown times/references remain absent. Request status is not a grant and does not require readers to access Argo, artifacts or state.

States are `Pending`, `WaitingForDependencies`, `WaitingForExecution`, `Accepted`, `Running`, `Succeeded`, `Failed`, `Blocked`, `Rejected`, `Cancelled`, `Expired`. Invalid preconditions/parameters terminate as Rejected before a Workflow exists. Unaccepted requests expire after 24 hours; no per-request scheduler knobs are exposed. Eligible backlog is bounded to 100 per stack and ordered by creation timestamp, name and UID, without promising global FIFO or unlimited throughput. Retention is maintainer-controlled for terminal records; the controller does not auto-delete them.

Acceptance reserves one logical execution identity with CAS on stack status. The attempt persists the base intent separately from effective inputs, request UID, override digest and effective intent digest. Partial status writes must converge to that same reservation. Retries retain the request identity and frozen inputs; a request in approval cannot be replaced by the next event. Request success is the operation's result, not proof of convergence of all base configuration after a partial operation. No external exactly-once effect is promised; workflows must implement idempotency and safe recovery.

## Authorization and installation

The default chart and Kustomize grant the controller only `get/list/watch` on requests and `update` on request status, in the selected watch scope. They create **no generic requester role**. Creation initially belongs to maintainers. Before delegating it, use an effective target-authorizing boundary: isolated namespace containing only permitted targets, a trusted integration enforcing authenticated client scope, or a tested admission policy. Kubernetes RBAC `create` with `resourceNames` does not constrain which stack a new request references. Client-supplied actor/reason metadata does not authenticate an actor.

Install or explicitly upgrade `config/crd/run-request.yaml` alongside the existing CRDs. Helm does not automatically upgrade installed CRDs; their owner must apply the reviewed schemas in place before deploying a controller that watches the new resource. Preserve stack UID, state binding and key; keep the old reconcile-slot schema unchanged. Existing defaults remain two controller replicas with cluster-wide watch enabled; namespace-restricted installations receive only the corresponding Role grants.

## Validation boundary

The contract tests check structure and installation parity. `TestEnvtestRunRequestSchemaAndRBAC` exercises the real API server's CEL constraints, immutable payload, status separation, strict unknown-field route and negative namespace/RBAC permissions. Runtime queue, reservation/recovery, governance and upgrade behavior require separate controller and Kind acceptance tests. Neither API admission nor request acceptance bypasses existing authorization/approval/claim checks.

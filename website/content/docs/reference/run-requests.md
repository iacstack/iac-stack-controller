---
title: Individual run requests
description: OnDemand, immutable preconditions, queue limits and safe inspection.
weight: 15
---

**Available in v0.5.0.** This is the RFC-003 contract; v0.4.0 does not implement individual requests. For the short workflow-first path, use [OnDemand Day2]({{< relref "/docs/tutorials/ondemand-day2" >}}). This reference explains what a request does and what the platform must protect.

## Define once, request separately

`Continuous` remains the default. `spec.reconciliation.mode: OnDemand` records a definition without running on create, edit or a timer. A valid eligible definition waits in `Idle`; this does not mean Verified or no drift. OnDemand rejects drift interval/cron, `lifecycle.destroy: true` and `deletionPolicy: Destroy`. Deletion retains infrastructure. Suspension and dependencies still hold new attempts.

Temporary inputs are constrained by a **map**, with rules for existing string inputs:

```yaml
inputs:
  instance_id: local-a
  operation: verify
allowedOverrides:
  instance_id:
    pattern: 'local-[ab]'
    maxLength: 7
  operation:
    enum: [install, verify]
```

Each rule requires enum, pattern, or both; both apply together. Patterns match the whole value. maxLength can narrow the limit but cannot be the only rule. No allowlist means no overrides. The Stack spec stays unchanged; the next request without overrides uses its base values.

## Submit and follow one identity

Use the v0.5.0 plugin with the same Kubernetes identity for the stack read and strict request creation:

```bash
kubectl iacstack run local-day2 --name install-a -n day2-operations \
  --input instance_id=local-a --input operation=install
kubectl iacstack request install-a -n day2-operations -o json
kubectl iacstack requests -n day2-operations --stack local-day2 --phase Running
```

The explicit name is the idempotency key **while that record exists**. Retrying the same name succeeds only if the entire immutable spec and current preconditions match. Divergent payload/preconditions are Conflict; the CLI never patches or replaces the record. Resolve an uncertain response by inspecting/retrying that name, not inventing another operation.

The CLI captures this request structure; manually created manifests must supply the actual current values:

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackRunRequest
metadata:
  name: install-a
  namespace: day2-operations
spec:
  stackRef:
    name: local-day2
    uid: REPLACE_WITH_CURRENT_STACK_UID
    generation: 1                 # Actual observed generation, required positive integer.
    revisionAnnotation: ""        # Exact current annotation; omitted means empty.
  runtimeOverrides:
    instance_id: local-a
    operation: install
```

Use `kubectl create --validate=strict -f request.yaml`. Namespace, stack UID, generation and exact `iacstack.io/revision` bind the definition; a stale request never follows a replacement. An absent revision annotation expects empty, never any revision. The whole spec is immutable. Strict field validation rejects unknown structured fields; other Kubernetes routes can prune them. The controller validates preserved override keys and values before reservation.

## Read the result, not just submission

| View | Meaning |
| --- | --- |
| Submitted/Pending | Stored or awaiting observation; no grant or outcome. |
| WaitingForDependencies / WaitingForExecution | Held before admission. |
| Accepted | Stack reservation exists; Workflow UID may still be unknown. |
| Running | Execution observed, possibly waiting for policy or human approval. |
| Succeeded / Failed / Cancelled | The bound operation's result, with known timestamps. |
| Rejected / Expired | No execution reserved; inspect the bounded reason. |
| Blocked | Investigate; a lost binding can mean closure is unknown and finishedAt absent. |

`request`/`requests` show references, digests and controller-observed state, not input values, free-form event messages or claimed actors. They need request read permissions, without Argo/state access. `requests` also supports `-A` and `-o json`. Exit `0` means a valid response, including an unknown/pending diagnostic; `2` is invalid arguments; `5` is an operational/API error. Forbidden and NotFound remain distinct. Reads are snapshots, not an atomic observation of request, Stack and Workflow.

`status STACK -o json` can include `execution.runRequest` for the current bound attempt. Its existing `request` field still describes the separate reconcile slot. Individual success records `RunSucceeded`/Idle and the request's result; it does not mark the base Stack globally Verified or update its global convergence/drift timestamps.

## Queue and retention

The controller allows 100 eligible **unaccepted** requests per Stack; the accepted active request is excluded. It orders eligible records by server creation timestamp, name and UID, rejecting excess as `BacklogLimit` without a Workflow. An unaccepted request expires after 24 hours as `RequestExpired`; this is not an execution timeout. Observation is asynchronous. There is no global FIFO, event broker or unlimited throughput promise.

Retain known terminal records under a platform-owned policy; no automatic deletion is installed. Deleting and recreating a name gives a new UID and ends that record's deduplication. External operations need idempotency/recovery beyond this lifetime. Deleting a request is not instantaneous revocation across objects: before claim the controller can cancel through the Stack reservation; after claim it follows that operation. A Blocked record with unknown closure must be investigated before GC.

## Permissions and runner contract

Request creation initially belongs to maintainers; the chart installs no generic requester Role. Kubernetes RBAC `create` with resourceNames cannot limit which Stack a new request references. Before delegation, establish an isolated namespace, trusted target-authorizing integration or tested admission boundary. Request-only access is neither target authorization nor business approval; client-supplied actor fields do not authenticate anyone.

Individual requests in either mode require a registered `contract.authorization: true` integration and v0.5.0 runner CLI. Set `IACSTACK_WORKFLOW_UID` to Argo `{{workflow.uid}}` in the claim Pod. Validate the enrolled target, preserve its identity/action context, request authorization and obtain the matching claim before mutation. A matching input pattern alone gives no target permission. Keep credentials/backend/code/workflow/policy/destruction settings out of overrides.

Bounds: 32 rules/entries; ASCII keys 1–64; values at most 256 Unicode characters without controls; enum 1–16; whole-value RE2 pattern 1–128; total override keys/values 8192 UTF-8 bytes checked by controller. Invalid entries reject the entire request. The [full API contract](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md) defines these details. See [workflow hardening]({{< relref "/docs/tutorials/secure-workflows#individual-operations" >}}) for domain, claim and recovery controls. Controller/CRDs/runner must be upgraded together; Helm does not upgrade installed CRDs automatically.

## v0.6.0 EKS field observations

Use a runner compatible with the controller: the tested v0.4.0 runner rejected the newer intent envelope, whereas v0.6.0 completed a request without overrides as `Succeeded / NoChanges`. An undeclared override key was rejected as `InvalidOverrides`; only explicitly allowed existing inputs may be overridden. A subsequent GitOps execution was observed after both a failed request and a successful no-change request. Do not assume one workflow per request in this release. Inspect the request resource directly and retain its workflow reference for diagnostics; `DERIVED_REQUEST` in stack status refers to a separate request slot. External EventBridge delivery was not tested in this session.

## v0.7 preview

A confirmed no-op preserves a previously verified base. A confirmed failure before claim remains visible. Applying changed overrides requires new base reconciliation. Inspect an uncertain outcome before recovery. A rejected key such as `event_source` contains the protected substring `source`. The receipt can name the key without exposing its value. [Try the individual request lab]({{< relref "/docs/tutorials/manual-run-request" >}}).

---
title: Trace a network change to its consumers
linkTitle: Output impact
description: Connect an explicit output selection to a read-only Check and find evidence for the current attempt.
archiveVersion: v0.9.0
weight: 3
---

**Composition and impact are independent.** A Composition groups Stacks in one request. Output Contracts V2 tells you whether a changed output affects a consumer. To explore the first case, [create two Stacks on Kind]({{< relref "/docs/getting-started/composition-kind" >}}).

[Verify V2 discovery]({{< relref "/docs/platform-090" >}}). This example uses direct stacks in `payments` and works independently of Composition. You need permission to read the producer and list stacks in that namespace. A namespace list can expose other teams' data. Ask the operator for an authorized view if access is restricted.

## Choose what to observe

Suppose `network` publishes `spec.outputs: [database_subnets, compute_subnets]`. Publish only approved non-sensitive values. For `db`, include this **spec fragment** in the reviewed declaration. The `compute` consumer subscribes to `compute_subnets` instead. The `app` stack depends only on `db`. The declaration alone does not create a network or register a checker.

```yaml
dependsOn:
  - name: network
    checkOnOutputChange: true
    checkOutputKeys: [database_subnets]
inputRefs:
  subnets:
    stack: network
    output: database_subnets
```

`inputRefs` supplies a typed value. `checkOutputKeys` selects impact for one edge. It requires `checkOnOutputChange: true` and every key consumed from that producer, including indirect uses. Allow 1–32 distinct keys per filter and at most 32 across filtered edges of a stack. Keep the broad subscription without the list if coverage is uncertain. A filter-only edit does not request Apply.

The first complete public map after a verified Continuous Apply establishes the baseline. A comparable change to `database_subnets` can request one read-only Check on `db`. The disjoint `compute` edge needs none. A downstream `app` remains a possible impact. Only a new eligible publication from `db` can trigger its own subscribers.

## Read the result

```sh
kubectl iacstack impact network --outputs -n payments -o json
kubectl -n payments get iacstack db -o jsonpath='{.status.dependencyImpactV2}'
```

Match source and target UIDs, the producer sequence and target generation. Read `depth`, `assessment`, `reason` and `checkState` separately. Compare the [sample projections](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/impact.json). The CLI can return success with `partial=true`. Treat any missing evidence as unknown.

| What you see | How to proceed |
|---|---|
| `Affected` or `TypeChanged` | Check the direct consumer's `checkRef` and the exact request UID. `Requested` is a delivery receipt. Inspect the Check outcome separately. |
| `Unchanged` | Comparable keys did not change. A broader digest may have changed for an unrelated key. |
| `Possible` | Inspect the next edge. A transitive relationship does not cause an automatic Check. |
| `Unknown`, stale or unsupported | Check the producer's `status.outputContractV2`, selection and checker profile. Wait for complete evidence. V1 can act only on an independent valid event. |

The complete public map is limited to 2,048 bytes. At 2,049 bytes the observed publication was unavailable. Prior values marked stale could not supply a fresh input. After recovery, inspect coverage gaps before drawing conclusions. The execution envelope has its own 4,096-byte limit. Where applicable the Tekton plan signal is limited to 2,700 bytes. Never truncate to fit.

A Check can report `ChangesDetected`. It does not acquire an Apply claim, mutate state or grant approval. Investigate the discrepancy and use the normal reviewed workflow for remediation.

## What survives cleanup

```sh
kubectl iacstack status db -n payments -o json
kubectl iacstack history db -n payments -o json
```

Start with the current execution and closure. Native history requires a retained Workflow or PipelineRun bound to this stack UID, access to the execution namespace and a compatible integration. If sequence 2 appears in the list, run the following query.

```sh
kubectl iacstack status db -n payments --sequence 2 -o json
```

After garbage collection, missing evidence stays unavailable. A forbidden read also leaves the outcome unknown to that reader. Check the retained request and authorized external observations. Logs, dashboards and artifacts have separate retention and may be incomplete. Neither the CLI nor a portal maintains a Controller archive. Never approve, retry or infer a successful operation from a chart, missing run or old plan. See [operator permissions]({{< relref "/docs/reference/operator-cli" >}}#history).

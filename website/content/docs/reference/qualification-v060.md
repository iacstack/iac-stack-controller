---
title: Checks, retries and approval
slug: execution-controls
aliases: ["/docs/reference/qualification-v060/"]
weight: 28
---

**v0.8.0** Inspect the current attempt before choosing an action. See [cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#windows) for scheduling and [Helm lifecycle]({{< relref "/docs/operations/helm-lifecycle" >}}) for migration.

## Operator commands

Choose the command for the situation. Each submission requires Kubernetes authorization. Retry requires a confirmed eligible failure before claim and the failed execution UID.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
```

For an isolated read-only check, choose a new name.

```sh
kubectl iacstack check consumer -n team --name inspect-42 -o json
kubectl get iacstackcheckrequest inspect-42 -n team -o json
```

For a pending change, inspect the plan.

```sh
kubectl iacstack steps consumer -n team
kubectl iacstack logs consumer -n team --step plan
kubectl iacstack plan consumer -n team
```

Only for a confirmed eligible failure, set `FAILED_UID` from the failed execution before submitting a retry.

```sh
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

Inspect execution.closure, retryEligible, retryBlockedReason and nextAllowedWindow. An absent value can mean unavailable. A reported capability describes the configured alias. It grants no access. Check pins the current target and runs only on an isolated read-only integration. Impact lists possible descendants in the namespace. Verified changes to a non-sensitive output digest can trigger a direct subscriber check. A check cannot start a downstream apply.

## Time, approval and retention

A deny takes precedence over an allow. Only periodic drift remediation and its retries are gated. Detection continues with compatible aliases. A completed claim protects an ongoing apply when the window closes. Explicit requests and desired changes remain governed independently. Managed approval uses one IaCStackApproval. A Tekton CustomRun waits without a runner pod. A PVC affinity assistant can still run. With reviewDigest enabled, verify the exact private sanitized preview before approval. The binary plan needs its own identity and verification. A legacy preview without a digest provides no such integrity proof.

Retain native runs and their children, request and decision objects, logs, private previews and state history for the required inspection period. The CLI cannot reconstruct expired objects. The new monitoring, engine, retry, opening timestamp and check metrics are cache snapshots. Missing data is not a negative result.

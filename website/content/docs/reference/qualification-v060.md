---
title: v0.6.0
weight: 28
---

Test the upgrade in isolation. Verify the [published digests](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.6.0) before installation. Argo is the default. Tekton is experimental. Select it per registered alias with a pinned Pipeline spec and the corresponding RBAC. A Tekton-only installation does not require Argo. In a mixed installation, use separate service accounts, namespaces or permissions as appropriate. Changing the alias of a live execution may invalidate its binding.

## Upgrade from v0.5.0

Inventory active attempts, approvals, pending requests, workflow identities, saved plans and state versions. Quiesce new work and settle in-flight changes. Preserve namespace, stack UID, alias, source revision and backend key. Check your release-specific chart and image digests. Apply the seven CRDs from that same distribution in place before upgrading Helm. Helm does not upgrade CRDs automatically. Keep the four existing CRDs. The additions are IaCStackClaim, IaCStackRetryRequest and IaCStackCheckRequest. Verify the old stack, resource, state lineage and a new revision before enabling new capabilities.

Only consider a quiescent rollback for a legacy-compatible stack that has never depended on the new controls. Keep all CRDs and state. The old binary cannot enforce remediation windows, claims, Tekton gates or the new requests. Stop and reconcile external state if an outcome is unknown. Never remove a CRD to undo an upgrade.

## Operator commands

Choose the command for the situation. Each submission requires Kubernetes authorization. Retry requires a confirmed eligible failure before claim and the failed execution UID.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
kubectl iacstack check consumer -n team --name inspect-42 -o json
kubectl get iacstackcheckrequest inspect-42 -n team -o json
kubectl iacstack steps consumer -n team
kubectl iacstack logs consumer -n team --step plan
kubectl iacstack plan consumer -n team
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

Inspect execution.closure, retryEligible, retryBlockedReason and nextAllowedWindow. An absent value can mean unavailable. A reported capability describes the configured alias. It grants no access. Check pins the current target and runs only on an isolated read-only integration. Impact lists possible descendants in the namespace. Verified changes to a non-sensitive output digest can trigger a direct subscriber check. A check cannot start a downstream apply.

## Time, approval and retention

A deny takes precedence over an allow. Only periodic drift remediation and its retries are gated. Detection continues with compatible aliases. A completed claim protects an ongoing apply when the window closes. Explicit requests and desired changes remain governed independently. Managed approval uses one IaCStackApproval. A Tekton CustomRun waits without a runner pod. A PVC affinity assistant can still run. With reviewDigest enabled, verify the exact private sanitized preview before approval. The binary plan needs its own identity and verification. A legacy preview without a digest provides no such integrity proof.

Retain native runs and their children, request and decision objects, logs, private previews and state history for the required inspection period. The CLI cannot reconstruct expired objects. The new monitoring, engine, retry, opening timestamp and check metrics are cache snapshots. Missing data is not a negative result.

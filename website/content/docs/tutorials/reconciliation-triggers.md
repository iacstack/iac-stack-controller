---
title: Schedule and request reconciliation
linkTitle: Reconciliation triggers
description: Configure periodic reconciliation or request a check through the Kubernetes API.
weight: 62
---

**v0.8.5 · Argo Workflows and Tekton Pipelines** Decide how to start work and when a periodic repair can begin. A trigger never grants approval. Use a verified test stack with an authorized workflow and a known state backend.

| I want to… | Choose |
| --- | --- |
| Check every 24 hours after the last run | `driftCheckInterval` |
| Check at fixed local times | `driftCheckSchedule` |
| Restrict when periodic repairs can start | [Remediation windows](#windows) in Helm values |
| Recheck the same intent after an event | [ReconcileRequest](#recheck) |
| Track one operation, optionally with temporary inputs | [RunRequest](#run-once) |

## 1. Choose a schedule

For a Continuous stack, configure one periodic schedule in its existing YAML. For example, to trigger checks at 08:00 and 18:00 Brasília time on weekdays:

```yaml
spec:
  reconciliation:
    driftCheckSchedule:
      cron: "0 8,18 * * 1-5"
      timeZone: America/Sao_Paulo
```

This is a fragment of the stack's declaration, not a complete manifest. Choose either a calendar schedule or an interval, for example:

```yaml
spec:
  reconciliation:
    driftCheckInterval: 24h
```

Use a five-field cron and an IANA time zone. Set only one schedule under `spec.reconciliation`. `OnDemand` accepts neither. Missed calendar times are skipped. For GitOps, edit the source in Git. A valid timer-only edit preserves the current intent. Check the observed generation before interpreting status.

The default `driftCheckMode: Reconcile` can lead to an apply. For [detection only]({{< relref "/docs/tutorials/read-only-drift" >}}), set `driftCheckMode: ReadOnly` with a compatible checker and separate read identity. This setting covers periodic checks. Initial provisioning and explicit changes still use the normal workflow.

## 2. Limit periodic repairs {#windows}

**Platform configuration.** Merge this fragment into the controller’s reviewed Helm values, keeping the selected workflow profile. Roll out the same configuration to all replicas. Argo requires authorization and `contract.controllerClaim: true` for a windowed integration. Tekton already uses the claim protocol. If you see `WindowHandshakeRequired`, fix the integration before retrying.

```yaml
driftRemediationWindows:
  - name: weekday-repair
    namespaces: [platform-system]
    kind: allow
    cron: "0 18 * * 1-5"
    duration: 2h
    timeZone: America/Sao_Paulo
  - name: friday-freeze
    namespaces: [platform-system]
    kind: deny
    cron: "0 19 * * 5"
    duration: 1h
    timeZone: America/Sao_Paulo
```

The 08:00 check can detect drift while repair is closed. Monday to Thursday a repair can start from 18:00 until just before 20:00. On Friday `deny` shortens that period to 18:00–19:00. These times apply to stacks in `platform-system`. Omitting `namespaces` makes a rule global. Any matching deny wins. When global and namespace allow rules both apply, both scopes must be open.

A closed window can leave `driftPending=true` and `WaitingForDriftRemediationWindow`. The controller can replan at the next opening or regular check. A new plan needs its own review. The window covers periodic repairs and their retries. It does not stop an apply after a successful claim or govern explicit requests, desired-state changes or destroy.

Inspect the stack below, substituting your own name and namespace. `NEXT_WINDOW_UTC` appears only when the controller can determine the next opening.

```bash
kubectl iacstack status network-uat -n platform-system
kubectl -n platform-system get iacstack network-uat -o json |
  jq '.status | {observedGeneration,driftPending,execution:(.execution |
    {trigger,origin,sequence,attempt,nextAllowedWindow,retryEligible,retryBlockedReason})}'
```

## 3. Request another check via Kubernetes API {#recheck}

For a stack with a request slot already provisioned by the platform, request a new check by incrementing its sequence. The platform creates `IaCStackReconcileRequest` once in the stack namespace, under the same name as the stack, bound to its UID.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: network-uat
  namespace: platform-system
spec:
  stackUID: REPLACE_WITH_CURRENT_STACK_UID
  sequence: 0
```

With the [v0.9.1]({{< relref "/docs/reference/iacstack-api#beta" >}}) Controller and CRDs, you can also use `iacstack.io/v1beta1`. Keep the binding to the Stack UID and the sequence of the existing request.

The platform must replace the placeholder with the actual UID, create the request once, and grant the requesting identity only the necessary permissions. See the [API contract and RBAC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

For an existing slot with sequence 0, an authorized client can request check 1:

```bash
kubectl -n platform-system get iacstackreconcilerequest network-uat -o yaml
kubectl -n platform-system patch iacstackreconcilerequest network-uat \
  --type=merge -p '{"spec":{"sequence":1}}'
kubectl iacstack status network-uat -n platform-system
```

Use the next sequence from your actual slot; multiple producers must coordinate or use a concurrency precondition. Repeat the same sequence when retrying delivery. A request acknowledges intent to check, not success; pending requests can coalesce. Never delete or reseed a slot merely to force another run.

## 4. Request one run {#run-once}

Use an authorized `Continuous` or `OnDemand` stack with individual requests enabled. This example uses `hello-stack` from the [OpenTofu lab]({{< relref "/docs/getting-started/helm" >}}#hello-stack). Run it after creation and before cleanup. It can start a real plan.

```bash
REQUEST="check-$(date -u +%Y%m%d%H%M%S)"
kubectl iacstack run hello-stack -n platform-system --name "$REQUEST"
kubectl iacstack request "$REQUEST" -n platform-system
kubectl iacstack status hello-stack -n platform-system
```

Read the same request again until it closes. With an unchanged target expect `Succeeded / NoChanges`. If submission times out, check that name before resubmitting. A different name can start another operation. For a change, verify the request and execution UID before approving. [Try a temporary input]({{< relref "/docs/tutorials/manual-run-request" >}}) or [compare text and JSON overrides]({{< relref "/docs/reference/run-requests" >}}#typed-replacements).

---
title: Inspect an individual event-driven run
description: Submit and track a RunRequest independently of the Stack declaration.
weight: 64
---

Start with a verified test stack, matching v0.8.5 components, Bash, jq and permission to submit a request. This exercise uses the Kubernetes API.

## 1. Request the unchanged definition

Confirm the selected stack is idle between runs and its registered workflow supports individual requests with authorization and the concrete Workflow UID claim. Inspect the plan/approval contract: even a request without overrides can run Apply if real changes exist. Do not use a production stack for this exercise.

Choose a unique Kubernetes resource name for this test; capture the UID, generation and revision from one API response. Submit without runtime overrides. The command below creates an immutable request, not a patch to the stack.

```bash
kubectl config current-context
NS=platform-system
read -r -p 'Disposable stack name: ' STACK
read -r -p 'Unique request name: ' REQUEST
SNAPSHOT="$(kubectl -n "$NS" get iacstack "$STACK" -o json)" &&
  jq -e --arg name "$REQUEST" '
    {
      apiVersion: "iacstack.io/v1alpha1",
      kind: "IaCStackRunRequest",
      metadata: {name: $name, namespace: .metadata.namespace},
      spec: {stackRef: {
        name: .metadata.name,
        uid: .metadata.uid,
        generation: .metadata.generation,
        revisionAnnotation: (.metadata.annotations["iacstack.io/revision"] // "")
      }}
    }' <<< "$SNAPSHOT" |
  kubectl create --validate=strict -f -
```

A create response confirms storage, not reservation or permission to apply. If the response is uncertain, inspect that name before retrying; do not create another name for the same event. See [request idempotency]({{< relref "/docs/reference/run-requests" >}}).

## 2. Follow the request, not only the current stack

```bash
kubectl -n "$NS" get iacstackrunrequest "$REQUEST" -w
# Stop the watch with Ctrl+C.
kubectl -n "$NS" get iacstackrunrequest "$REQUEST" -o json |
  jq '.status | {phase, reason, closure, sequence, attempt, workflow, baseIntentHash, intentHash}'
kubectl iacstack status "$STACK" -n "$NS"
```

Expect `Succeeded / NoChanges` for a confirmed no-op. Record the workflow name, namespace and UID from the request. Later attempts can replace the current stack status. `DERIVED_REQUEST` refers to a separate reconcile slot.

If there is a plan with changes, follow the configured [approval contract]({{< relref "/docs/operations/approval" >}}). The external request never grants approval.

## 3. Understand invalid overrides and retention

Only existing input names explicitly allowed by `spec.allowedOverrides` can be overridden; absence of rules denies overrides. An undeclared key was rejected as `InvalidOverrides` without an execution reservation in the lab. Use the [API reference]({{< relref "/docs/reference/run-requests" >}}) to check names, JSON types and bounds. Avoid changing the allowlist just to make a rejected event run. Keep records for deduplication and diagnostics under the platform's retention policy; do not delete an active or unknown-closure record to cancel execution.

For retained attempts, use [history and logs by sequence]({{< relref "/docs/reference/operator-cli" >}}#history).

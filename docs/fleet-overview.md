# IaC Stack fleet overview

Use the optional kubectl plugin to see which stacks are healthy, blocked, or waiting for attention. Install the `iacstack` CLI and place the [kubectl plugin](../examples/composable-pipeline/kubectl-iacstack) on your PATH. `iacstack kubectl list` is equivalent.

```sh
kubectl iacstack list
kubectl iacstack list -n platform-system -l 'environment=production'
kubectl iacstack list -n platform-system --state approval
kubectl iacstack list -A --state drift -o json
```

The default is the namespace in the current context (or `default`). Use `-n` for one namespace or `-A` for a cluster-wide list. The plugin uses the active Kubernetes identity and requires `list` on `iacstacks.iacstack.io` in the chosen scope. It does not fall back to broader permissions, request access to Argo or Pods, or read Terraform state or logs.

The summary shows the current condition and its reason, age in seconds since the condition transitioned (not the age of the current reason, last retry, or last check), and the Workflow namespace/name recorded in status, when present. The Workflow may have already completed. When more than one condition is true, the summary prefers the first one for the current generation; otherwise it keeps the order reported by the controller. A stale condition is marked with `conditionCurrent: false` when it was observed for an older generation; its age still describes that reported condition. A stack with no condition is `unknown`. Drift can be unknown; `--state drift` matches both an active drift condition and a previously recorded unresolved drift, even when another condition is current. `--state approval` matches a pending approval in an unfinished execution reported as waiting and explicitly marked `Pending`, not all forms of waiting. Run `kubectl iacstack list --help` for the full state list.

Use `-o json` for a sorted array of summary rows. Absent condition time, drift, and Workflow fields are omitted rather than guessed.

For a single stack, use [`kubectl iacstack status STACK -n NAMESPACE -o json`](reconciliation-triggers.md#inspect-one-request).
It distinguishes the current execution from a newer request using named reads.
Fleet listing keeps its original permissions and does not query request slots.

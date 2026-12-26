---
title: Operator CLI
description: Inspect stacks, review plans and retrieve logs with kubectl.
weight: 24
---

The operator CLI uses your authorized Kubernetes context. It is distinct from the [internal runner CLI]({{< relref "/docs/reference/execution-cli" >}}).

## Installation and prerequisites {#install}

**v0.8.0 candidate. Wait for qualified packages.** Select the matching package for your platform in [official releases](https://github.com/iacstack/iac-stack-controller/releases). The v0.6.0 release does not include the standalone ZIP. See [Krew installation options]({{< relref "/docs/getting-started/krew" >}}) for the index status.

On Linux or WSL x86-64, follow the [installation guide]({{< relref "/docs/getting-started/install-cli" >}}) to verify the SHA-256 and extract the plugin. For other systems, choose only a platform listed in the release. Check the ZIP digest against `kubectl-iacstack-SHA256SUMS` and the release notes. Extract into a new directory and add it to `PATH`. The Windows executable is `kubectl-iacstack.exe`.

The plugin needs kubectl. You can skip Go, the repository checkout, a shell wrapper and the Argo CLI. Confirm that only one plugin is active and that the version matches the guide.

```bash
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

## Follow a stack

Check the current context before using the Kind example. Substitute your stack name and namespace.

```bash
kubectl config current-context
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl iacstack artifacts hello-stack -n platform-system
```

## Command reference

| Command | Purpose |
| --- | --- |
| list | List stacks; accepts -A, -l SELECTOR, --state STATE and -o json. |
| workflows list / workflows describe NAME | Discover visible definitions in the execution namespace with -n NS and --engine argo or --engine tekton. |
| history STACK | List retained executions for the current stack UID with optional -o json. |
| status STACK | Inspect status; accepts -o json. |
| steps STACK | List current execution nodes. |
| logs STACK | Retrieve logs using --step STEP or --node ID; optional --container NAME. |
| artifacts STACK | List outputs; select --step STEP or --node ID and --artifact NAME. |
| plan STACK | Retrieve the exact pending approval artifact. |
| approve STACK | Approve with --plan-id ID and required --field KEY=VALUE fields. |
| reject STACK | Reject with --plan-id ID and required fields. |
| run STACK --name REQUEST | Submit a request. `--input KEY=VALUE` sends text. `--input-json KEY=JSON` preserves the type in the [v0.8 candidate]({{< relref "/docs/reference/run-requests#typed-replacements" >}}). |
| request REQUEST / requests | Inspect a request or list visible requests. |
| impact STACK | List possible downstream impacts in the namespace. |
| check STACK --name REQUEST | Request a read-only check for a compatible alias. |
| retry STACK --execution-uid UID | Request a retry of an eligible execution. |

Discovery shows Argo WorkflowTemplates or Tekton Pipelines visible under your RBAC permissions. The controller separately checks whether it can run a definition.

## Investigate a previous execution {#history}

Use `steps` for observed steps. `steps --verbose` also shows full names, types and `NODE_ID`. Ambiguous Argo names automatically expand the table. In loops or retries, select `--node ID` instead of a repeated name.

Choose a number listed by `history`. This example uses sequence 2 and the `plan` step.

```bash
kubectl iacstack history hello-stack -n platform-system
kubectl iacstack status hello-stack -n platform-system --sequence 2 -o json
kubectl iacstack steps hello-stack -n platform-system --sequence 2 --verbose
kubectl iacstack logs hello-stack -n platform-system --sequence 2 --step plan --raw
kubectl iacstack artifacts hello-stack -n platform-system --sequence 2
```

`history` and `status --sequence` return engine evidence with the same JSON shape, filtering `items` to one sequence for the latter. `nativeState` reflects the Workflow or the PipelineRun Succeeded condition. The CLI does not reconstruct readiness, approvals or infrastructure state. Plain `status` keeps the current stack JSON. Decision and retry commands reject `--sequence`.

You need read access to the stack and list access to Workflows or PipelineRuns in its recorded execution namespace. Tekton lists can contain other stacks before local filtering. Restrict namespace access because these resources can include parameters. Discovery checks the current stack UID, namespace, sequence, execution identity and binding. A collision or invalid identity stops the query. Limit engine writes to trusted components.

History covers only the currently recorded engine and namespace. Incompatible binding changes, retention, Pod deletion and Argo node offloading can make evidence unavailable. There is no permanent archive. For Tekton also grant read access to the bound TaskRuns and CustomRuns and the selected Pod. Review download requires get access to the specific immutable Secret. An approval CustomRun has no Pod logs.

`logs` defaults to `main` in Argo. In Tekton, `--step plan` and `--step apply` select the role even when the task has another name. The names `plan`, `approval` and `apply` always select roles. Use `steps --verbose` to find the TaskRun UID in `NODE_ID`. For multiple steps supply `--node ID --container step-NAME` using a container from that TaskRun. The [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) identify evidence even when task names differ. For an auxiliary TaskRun, use `logs STACK --step preflight` with the actual task name. For a matrix, supply the full TaskRun name from `kubectl get taskruns` in the execution namespace. Only the selected child is fetched for auxiliary logs. An auxiliary failure cannot establish an apply failure. By default `logs` skips empty lines and the exact successful Argo executor footer. `--raw` preserves bytes returned by kubectl. Protect logs and artifacts.

## Review and permissions

- `status` reads IaC Stack resources. On Argo, `steps` and `artifacts` read the Workflow. Logs also require permission to list pods and read `pods/log` in the execution namespace.
- On [Kind]({{< relref "/docs/getting-started/quickstart" >}}#review) and [EKS with a PVC]({{< relref "/docs/eks-labs" >}}#review), `plan` reads text embedded in the Workflow. Anyone who can read the Workflow can see that text. Use sample data.
- In [the advanced S3 lab]({{< relref "/docs/eks-labs/s3" >}}#review), the plan is external. For download and approval, set `IACSTACK_ARGO_URL` to the trusted HTTPS endpoint and `IACSTACK_ARGO_TOKEN` to a short-lived token. Listing artifacts does not download their contents.
- These guides use `IaCStackApproval`. The reviewer needs permission to create a decision. Check the execution and exact plan ID before deciding. The plugin verifies the preview digest when reading and approving these plans. If retrieval fails or identity changes, stop and repeat the review. Technical authorization and claim are still required before mutation.

See [approval]({{< relref "/docs/operations/approval" >}}), [RBAC]({{< relref "/docs/operations/rbac-identity" >}}) and [troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}#stack-status).

## Inspect a v0.8 attempt

`EXECUTION_SEQUENCE` counts reservations for this stack. `ATTEMPT` starts at zero and increments for automatic retries. `READ_ONLY_CHECK` describes the separate check operation. A scheduled `DriftCheck` can still reach apply through the workflow's normal controls.

`RUN_REQUEST` and `RUN_REQUEST_UID` identify an individual operation. Check the current receipt with `kubectl iacstack request NAME -n NS`. A missing reconcile slot is normal. JSON still carries its status. When a failed step can be tied to the native execution, status can show the step, node and exit code with a suggested log command. If evidence is missing, inspect `steps`. Access to logs is separate from access to status.

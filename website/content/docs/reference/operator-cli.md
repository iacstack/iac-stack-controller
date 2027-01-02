---
title: Operator CLI
description: Inspect stacks, review plans and retrieve logs with kubectl.
weight: 24
---

The operator CLI uses your authorized Kubernetes context. It is distinct from the [internal runner CLI]({{< relref "/docs/reference/execution-cli" >}}).

## Reading operational status in v0.9.2 {#operational-status}

Use the [v0.9.2 CLI]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) with the matching Controller. This example uses a Stack named `web-stack`. To follow two children, try the [Composition Quickstart]({{< relref "/docs/getting-started/composition-kind" >}}).

```bash
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack describe web-stack -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart -o json
kubectl iacstack status web-stack -n iacstack-quickstart --legacy
```

```text
NAME       STATUS                  APPROVAL  DRIFT    NEXT ACTION  AGE
web-stack  Awaiting authorization  Approved  Unknown  Wait         5m
```

**Do I approve again?** No. In the example above the reviewer already approved the plan. The workflow still needs write authorization. Read these columns together:

| STATUS | APPROVAL | What to do |
| --- | --- | --- |
| Awaiting approval | Pending | Review the current plan before deciding. |
| Awaiting authorization | Approved | Wait for write authorization. Do not submit another vote. |
| Applying | Approved | Follow the run. Approval alone does not prove the outcome. |

In `describe`, **Decision delivery** tells you whether the vote reached the workflow. **Write authorization** tracks technical permission. Check **Closure** and **Effect** separately: a closed run may have failed. Verify an uncertain write at the target before retrying. **Allowed** describes policy permission. **Scheduled** means the Controller already scheduled a retry.

### Find the Stack with drift

When you see `Detected`, list the affected Stacks. For a Composition, replace `NAME` with the request name and check the children, counts and next action.

```bash
kubectl iacstack list --state drift -n iacstack-quickstart
kubectl iacstack composition describe NAME -n iacstack-quickstart -o json
```

A pending review or a blocker can take precedence over `DriftDetected` in the Composition phase. Confirm recovery with a current `In sync` observation on the Stack.

### What counts as evidence

- `AGE` measures time since Stack creation. `CONDITION_AGE_SECONDS` in `list` measures the age of the condition. Check the raw execution phase with `kubectl get iacstacks -o wide`.
- Read `.summary` in CLI JSON or `.status.summary` on the API object. Missing or stale evidence leaves the affected value `Unknown`. A dash means not applicable or no next action.
- An accepted request reserves work. Use `requests` for the request phase and `history` for retained engine evidence.

The default table also applies through pipes. Switch automation to `-o json` or use `--legacy` for the support keys. Keep the existing workflow and approval process. See the [field and migration guide](https://github.com/iacstack/iac-stack-controller/blob/v0.9.2/docs/operational-status-v0.9.1.md#migration-and-rollback) for mixed versions, rollback and consumer tests.

## Installation and prerequisites {#install}

[v0.9.2 CLI]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) · [Controller upgrade]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}})

[Install the v0.9.0 CLI for Linux, Windows or macOS]({{< relref "/docs/platform-090/installation#cli" >}})

[v0.9.0 · Output impact and evidence after cleanup]({{< relref "/docs/platform-090/impact" >}})

**v0.8.5** Select the matching package for your platform in [official releases](https://github.com/iacstack/iac-stack-controller/releases). See [Krew installation options]({{< relref "/docs/getting-started/krew" >}}) for the index status.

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
kubectl iacstack list -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack steps web-stack -n iacstack-quickstart
kubectl iacstack logs web-stack -n iacstack-quickstart --step plan --container main
kubectl iacstack artifacts web-stack -n iacstack-quickstart
```

In the Quickstarts, `--container main` selects the main Argo container and the CLI maps it to `step-main` on Tekton. Use `steps --verbose` to identify other names. For EKS, replace `web-stack` with `bucket-stack`. Discovery uses the engine namespace.

```bash
kubectl iacstack workflows list -n argo --engine argo
```

For Tekton, run the equivalent command.

```bash
kubectl iacstack workflows list -n tekton --engine tekton
kubectl iacstack logs web-stack -n iacstack-quickstart --step plan --container step-main
```

## Command reference

Use `-n NS` to select the stack or request namespace. Use the engine namespace for `workflows`. Brackets mark optional arguments. Replace uppercase placeholders with values from your run.

| Command | Purpose |
| --- | --- |
| `generate workflow` | [Generator]({{< relref "/docs/getting-started/generate" >}}) |
| `contract validate FILE` / `contract test FILE` | Check the contract offline. See `--profile FILE`, `--case C09` and `--output json`. |
| `list [-n NS \| -A] [-l SELECTOR] [--state STATE] [-o json]` | Summarize visible stacks. |
| `workflows list` | List definitions with `-n NS` and `--engine argo` or `--engine tekton`. |
| `workflows describe NAME` | Inspect a definition in the engine namespace. |
| `history STACK [-o json]` | List retained runs for the current stack UID. |
| `status STACK [--sequence N] [-o json]` | Inspect the current or a previous attempt. |
| `steps STACK [--verbose] [--sequence N]` | Identify observed steps and IDs. |
| `logs STACK (--step STEP \| --node ID) [--container NAME] [--sequence N] [--raw]` | Read logs from one Pod. Select the container for a multi-step Tekton task. |
| `artifacts STACK [--sequence N] [--step STEP \| --node ID] [--artifact NAME]` | List outputs or read one exact artifact. |
| `plan STACK` | Read the pending approval preview. |
| `approve STACK --plan-id ID [--field KEY=VALUE]` | Approve the exact review. Include the required fields. |
| `reject STACK --plan-id ID [--field KEY=VALUE]` | Reject the specified plan. |
| `run STACK --name REQUEST [--input KEY=VALUE] [--input-json KEY=JSON] [-o json]` | Submit an immutable request. `--input` sends text. `--input-json` preserves the [type]({{< relref "/docs/reference/run-requests#typed-replacements" >}}). |
| `requests [--stack STACK] [--phase PHASE] [-n NS \| -A] [-o json]` | Filter visible requests. |
| `request REQUEST [-o json]` | Read the receipt by request name. |
| `impact STACK` | List possible downstream impacts in this namespace. |
| `check STACK --name REQUEST [-o json]` | Request a read-only check for a compatible alias. |
| `retry STACK [--execution-uid UID] [-o json]` | Retry an eligible failure. Supply the UID to target the exact execution. |

Discovery shows Argo WorkflowTemplates or Tekton Pipelines visible under your RBAC permissions. The controller separately checks whether it can run a definition.

## Investigate a previous execution {#history}

Use `steps` for observed steps. `steps --verbose` also shows full names, types and `NODE_ID`. Ambiguous Argo names automatically expand the table. In loops or retries, select `--node ID` instead of a repeated name.

Choose a number listed by `history`. This example uses sequence 2 and the `plan` step.

```bash
kubectl iacstack history web-stack -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart --sequence 2 -o json
kubectl iacstack steps web-stack -n iacstack-quickstart --sequence 2 --verbose
kubectl iacstack logs web-stack -n iacstack-quickstart --sequence 2 --step plan --container main --raw
kubectl iacstack artifacts web-stack -n iacstack-quickstart --sequence 2
```

`history` and `status --sequence` return engine evidence with the same JSON shape, filtering `items` to one sequence for the latter. `nativeState` reflects the Workflow or the PipelineRun Succeeded condition. The CLI does not reconstruct readiness, approvals or infrastructure state. `status -o json` without a sequence returns the current Stack view. Decision and retry commands reject `--sequence`.

You need read access to the stack and list access to Workflows or PipelineRuns in its recorded execution namespace. Tekton lists can contain other stacks before local filtering. Restrict namespace access because these resources can include parameters. Discovery checks the current stack UID, namespace, sequence, execution identity and binding. A collision or invalid identity stops the query. Limit engine writes to trusted components.

History covers only the currently recorded engine and namespace. Incompatible binding changes, retention, Pod deletion and Argo node offloading can make evidence unavailable. There is no permanent archive. For Tekton also grant read access to the bound TaskRuns and CustomRuns and the selected Pod. Review download requires get access to the specific immutable Secret. An approval CustomRun has no Pod logs.

`logs` defaults to `main` in Argo. In Tekton, `--step plan --container main` and `--step apply` select the role even when the task has another name. The names `plan`, `approval` and `apply` always select roles. Use `steps --verbose` to find the TaskRun UID in `NODE_ID`. For multiple steps supply `--node ID --container step-NAME` using a container from that TaskRun. The [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) identify evidence even when task names differ. For an auxiliary TaskRun, use `logs STACK --step preflight` with the actual task name. For a matrix, supply the full TaskRun name from `kubectl get taskruns` in the execution namespace. Only the selected child is fetched for auxiliary logs. An auxiliary failure cannot establish an apply failure. By default `logs` skips empty lines and the exact successful Argo executor footer. `--raw` preserves bytes returned by kubectl. Protect logs and artifacts.

## Review and permissions

- `status` reads IaC Stack resources. On Argo, `steps` and `artifacts` read the Workflow. Logs also require permission to list pods and read `pods/log` in the execution namespace.
- On Kind and EKS, `plan` reads the Argo Workflow or the immutable Tekton Secret. Restrict access to both.
- In the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}#review), S3 stores state. Review text comes from the Argo Workflow or an immutable Tekton Secret.
- These guides use `IaCStackApproval`. The reviewer needs permission to create a decision. Check the execution and exact plan ID before deciding. The plugin verifies the preview digest when reading and approving these plans. If retrieval fails or identity changes, stop and repeat the review. Technical authorization and claim are still required before mutation.

See [approval]({{< relref "/docs/operations/approval" >}}), [RBAC]({{< relref "/docs/operations/rbac-identity" >}}) and [troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}#stack-status).

## Inspect a v0.8.5 attempt

`EXECUTION_SEQUENCE` counts reservations for this stack. `ATTEMPT` starts at zero and increments for automatic retries. `READ_ONLY_CHECK` describes the separate check operation. A scheduled `DriftCheck` can still reach apply through the workflow's normal controls.

`RUN_REQUEST` and `RUN_REQUEST_UID` identify an individual operation. Check the current receipt with `kubectl iacstack request NAME -n NS`. A missing reconcile slot is normal. JSON still carries its status. When a failed step can be tied to the native execution, status can show the step, node and exit code with a suggested log command. If evidence is missing, inspect `steps`. Access to logs is separate from access to status.

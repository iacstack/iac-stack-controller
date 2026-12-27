---
title: Execution CLI reference
description: Commands, Argo output transport, result semantics and authorization.
weight: 25
---

**Engine boundary.** The transport examples below use Argo. Tekton Pipelines is supported in v0.8.0 and requires explicit configuration. It observes intermediate TaskRun results before authorizing Apply. A managed CustomRun waits for the controller's existing approval decision. Verify the sanitized preview against its own digest when required and validate the private saved plan independently. The runner must obtain the required technical claim before mutation. [Architecture]({{< relref "/docs/architecture" >}}) · [Operator API]({{< relref "/docs/reference/iacstack-api" >}})

The `iacstack` CLI runs inside workflow Pods. It is the reference client of the execution contract, not a replacement for kubectl, Terraform, OpenTofu or your pipeline. Use the binary included in the release runner or copy it into [your own image]({{< relref "/docs/tutorials/custom-runner" >}}).

## 1. Receive the intent

Declare the workflow argument `intent` in the WorkflowTemplate and pass it to each relevant script or container as environment variables:

```yaml
env:
  - name: INTENT
    value: "{{workflow.parameters.intent}}"
  - name: WORKFLOW
    value: "{{workflow.name}}"
```

Version 0.8.0 preserves types in `intent.inputs`. See the [JSON file examples for Terraform, OpenTofu and Ansible]({{< relref "/docs/reference/execution-contract#json-files" >}}).

The CLI validates the envelope, including the workflow/intent identity. `WORKFLOW` confirms the transport identity when set. Use `iacstack --intent-file /path/intent.json --output-dir /path/outputs COMMAND` to override the input and output directory; global flags precede the command. By default it reads `INTENT` and writes private atomic files under `/tmp`. The workflow is responsible for target validation and resolving the effective source, including honoring a supplied pinned reference and existing binding.

## 2. Command reference

| Command | Output / effect |
| --- | --- |
| `intent read` | Validated JSON envelope on stdout |
| `intent get PATH` | Value relative to `intent`; strings as text, other values as JSON |
| `resolve --reference REV --binding BINDING` | `/tmp/resolved-source` |
| `progress --phase Running\|Waiting [--drift-detected]` | `/tmp/execution-state` |
| `authorization request --token TOKEN` | `authorization-request` |
| `authorization claim --token TOKEN [--timeout 30s]` | Atomic claim in IaCStack status through Kubernetes API |
| `result --outcome Verified\|NoChanges\|Blocked\|Cancelled` | `execution-result` |

These commands illustrate the protocol; place them in the appropriate steps of your pipeline rather than reporting success unconditionally:

```bash
iacstack intent read > /tmp/intent.json
iacstack intent get sourceRef.repository
iacstack intent get operation
# REV and BINDING are resolved and validated by your workflow.
iacstack resolve --reference "$REV" --binding "$BINDING"
iacstack progress --phase Running
# When observed:
iacstack progress --phase Waiting --drift-detected
# After a no-change apply plan:
iacstack result --outcome NoChanges
# OR after applying and verifying a change:
# iacstack result --outcome Verified
```

Progress and result accept `--reason CODE`, `--message TEXT`, and repeated `--detail KEY=VALUE`. Keep diagnostics short and non-sensitive. Do not log the full intent or copy plans, credentials or state into outputs. Envelopes are limited to 4 KiB.

## 3. Publish outputs to Argo

Creating a file in a Pod is not sufficient: the template must expose it with a matching global parameter. The direct workflow declares the following outputs at the template level (sibling of script):

```yaml
outputs:
  parameters:
    - name: execution-binding
      globalName: execution-binding
      valueFrom:
        path: /tmp/resolved-source
        default: ""
    - name: execution-result
      globalName: execution-result
      valueFrom:
        path: /tmp/execution-result
        default: ""
```

Configure the same names under the alias in Helm values. For progress and authorization, map `/tmp/execution-state` and `/tmp/authorization-request` similarly in the steps producing them. Optional signals must not become required inputs in an integration that omits them. Outputs are observed when Argo publishes them; writing a file alone does not notify the controller immediately.

Use `executionBinding`, `executionProgress`, `authorizationRequest` and `executionResult` in the registry. Argo names are configurable; the files written by CLI v0.5.0 have their own names. The mapping below connects those two parts without changing envelopes or status.

## 4. Authorization-enabled workflow

Human or policy approval decides whether a change is acceptable. The controller grant verifies current execution identity and intent. They are distinct.

The alias must use this contract mapping:

```yaml
contract:
  authorization: true
parameters:
  input:
    intent: intent
  output:
    executionBinding: execution-binding
    executionProgress: execution-progress
    authorizationRequest: authorization-request
    executionResult: execution-result
```

After source resolution, plan and policy/approval, derive a token from the exact reviewed plan and execution context (including backend binding), then run in a dedicated request step:

```bash
iacstack authorization request --token "$TOKEN"
```

Publish its output:

```yaml
outputs:
  parameters:
    - name: authorization-request
      globalName: authorization-request
      valueFrom:
        path: /tmp/authorization-request
```

Complete the request step so Argo can expose the request. In a later mutation step, retrieve and verify the identical saved plan, effective revision, target binding and token. Only then run:

```bash
set -euo pipefail
iacstack authorization claim --token "$TOKEN" --timeout 30s
# Only after successful claim, execute the verified saved plan.
# Verify the actual outcome before publishing Verified.
```

With `ControllerClaimV1`, grant the trusted runner `get` on the target IaCStack and `create` on `iacstackclaims` in the stack namespace. The controller records the claim in status. The runner waits for the matching UID and grant before mutation. Only the older `LegacyPatch` protocol requires a status patch, restricted by admission to the permitted identity and claim. Keep engine, infrastructure and backend permissions separate. Never give operational clients status write access.

The claim uses Kubernetes API credentials and an atomic resourceVersion check. Timeout defaults to 30s and must be positive, at most five minutes. Exit codes:

| Code | Meaning |
| --- | --- |
| 0 | Success; claim write confirmed by API |
| 2 | Invalid command, intent or envelope |
| 3 | Claim rejected by current intent |
| 4 | Claim timeout |
| 5 | Operational failure or ambiguous write |

Never apply when claim exits nonzero. A claim is not a human approval or an infrastructure lock. For `contract.authorization: false`, omit both authorization commands and the authorization output mapping; the controller cannot atomically identify the start of apply and waits for the active attempt to finish.

## 5. Choose the terminal result

| Outcome | When to use |
| --- | --- |
| NoChanges | Apply plan confirms no change; no mutation is required |
| Verified | Applied and verified change, or verified destroy; claim required when authorization is enabled |
| Blocked | Functional refusal, including invalid target or policy rejection before mutation |
| Cancelled | Deliberate cancellation without starting mutation |

NoChanges and Verified require native Argo Succeeded. A native failure without a functional result is an operational failure; native success without a valid result blocks reconciliation. Publish source resolution before progress, authorization or success. A Blocked result may be published before resolution for input rejection. For destruction, use Verified after verifying absence, not NoChanges.

The workflow owns Git, backend identity and locking, policy, credentials, plan integrity, apply and verification. The controller owns scheduling, attempt exclusivity, reconciliation and contract state.

[Full transport specification](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-contract.md) · [CLI implementation guide](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-cli.md) · [Create a workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Adopt an existing pipeline]({{< relref "/docs/tutorials/bring-your-own" >}})

## Individual-request UID (v0.5.0)

For `IaCStackRunRequest`, use the CLI that matches the controller version and set this in the mutation Pod alongside INTENT and WORKFLOW:

```yaml
env:
  - name: IACSTACK_WORKFLOW_UID
    value: "{{workflow.uid}}"
```

The claim checks the concrete Workflow UID and frozen request/base identity. Missing or wrong UID fails closed; never mutate on any nonzero claim result. Individual requests require `contract.authorization: true`, in Continuous and OnDemand; the handshake-free legacy option above does not apply. Retry uses the saved inputs; another request cannot replace the reviewed action. The [operator request commands]({{< relref "/docs/reference/run-requests#submit-and-follow-one-identity" >}}) use the current Kubernetes identity and do not grant approval or target access. v0.4.0 runners do not implement this individual-request path.

## Operator CLI versus runner CLI

The workstation plugin `kubectl iacstack` is distinct from the runner protocol commands above. A wrapper alone is not sufficient: its executable must be available on PATH. Check `kubectl iacstack --help` before following examples. In the v0.6.0 EKS session, `status STACK -n NAMESPACE`, `steps STACK -n NAMESPACE` and `logs STACK -n NAMESPACE --step Terraform-Plan` worked. Step names must match exactly; use `--node ID` to disambiguate. Logs select the current workflow, not historical executions. `plan` retrieves the exact pending approval artifact; `approve` and `reject` require `--plan-id ID` and a compatible managed approval gate. Artifact fetches may require `IACSTACK_ARGO_URL` (trusted HTTPS) and `IACSTACK_ARGO_TOKEN`. Never publish tokens. Precompiled distribution and Krew are not established by this guide.

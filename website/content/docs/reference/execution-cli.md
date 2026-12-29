---
title: Execution CLI reference
description: Intent, review, authorization and result publication on Argo and Tekton.
weight: 25
---

The `iacstack` CLI is a reference implementation for runners. Bring your own image, plugins or another implementation of the [contract]({{< relref "/docs/reference/execution-contract" >}}). Stack operators use [`kubectl iacstack`]({{< relref "/docs/reference/operator-cli" >}}).

Pass global flags before the command. Keep the output directory private and writable.

```text
iacstack [--intent-file FILE] [--output-dir DIR] COMMAND
```

## 1. Receive the intent

Declare the workflow argument `intent` in the WorkflowTemplate and pass it to each relevant script or container as environment variables:

```yaml
env:
  - name: INTENT
    value: "{{workflow.parameters.intent}}"
  - name: WORKFLOW
    value: "{{workflow.name}}"
  - name: IACSTACK_WORKFLOW_UID
    value: "{{workflow.uid}}"
```

Version 0.8.5 preserves types in `intent.inputs`. See the [JSON file examples for Terraform, OpenTofu and Ansible]({{< relref "/docs/reference/execution-contract#json-files" >}}).

The CLI validates the envelope, including the workflow/intent identity. `WORKFLOW` confirms the transport identity when set. Use `iacstack --intent-file /path/intent.json --output-dir /path/outputs COMMAND` to override the input and output directory; global flags precede the command. By default it reads `INTENT` and writes private atomic files under `/tmp`. The workflow is responsible for target validation and resolving the effective source, including honoring a supplied pinned reference and existing binding.

## 2. Command reference

| Command | Output / effect |
| --- | --- |
| `intent read` | Validated JSON envelope on stdout |
| `intent get PATH` | Value relative to `intent`; strings as text, other values as JSON |
| `execution binding --reference REV --binding BINDING` | `/tmp/resolved-source` |
| `execution progress --phase Running\|Waiting [--drift-detected]` | `/tmp/execution-state` |
| `approval request --plan-id ID --artifact NAME [--ttl 24h] [--require FIELD] [--review-file FILE]` | `/tmp/iacstack-approval-request` |
| `approval plan-path` | Reads stack JSON from stdin and identifies the plan |
| `approval decide --plan-id ID --decision Approve\|Reject [--field KEY=VALUE]` | Builds the decision from stack JSON on stdin |
| `authorization request --token TOKEN` | `/tmp/authorization-request` |
| `authorization claim --token TOKEN [--timeout 30s]` | Requests the claim and waits for confirmation |
| `execution result --outcome Verified\|NoChanges\|Blocked\|Cancelled` | `/tmp/execution-result` |
| `report plan [--output FILE]` | Read plan JSON from stdin and write HTML to stdout or a file. Protect the plan data. |

These commands illustrate the protocol; place them in the appropriate steps of your pipeline rather than reporting success unconditionally:

```bash
iacstack intent read > /tmp/intent.json
iacstack intent get sourceRef.repository
iacstack intent get operation
# REV and BINDING are resolved and validated by your workflow.
iacstack execution binding --reference "$REV" --binding "$BINDING"
iacstack execution progress --phase Running
# When observed:
iacstack execution progress --phase Waiting --drift-detected
# After a no-change apply plan:
iacstack execution result --outcome NoChanges
# OR after applying and verifying a change:
# iacstack execution result --outcome Verified
```

Progress and result accept `--reason CODE`, `--message TEXT`, and repeated `--detail KEY=VALUE`. Keep diagnostics short and non-sensitive. Do not log the full intent or copy plans, credentials or state into outputs. Envelopes are limited to 4 KiB.

### Review and result options

- `--plan-id` identifies the reviewed change with 64 lowercase hexadecimal characters. `--artifact` selects the artifact name. The change ID and review digest must differ.
- `--ttl` accepts 1 second through 15 days. Repeat `--require` for up to six unique decision fields. Use valid DNS labels and reserve `approval` for the engine.
- `--review-file` binds the exact text bytes to `IACSTACK_WORKFLOW_UID`. Provide 1 byte to 512 KiB. The Argo example additionally requires fewer than 12,000 characters. Only include public data.
- `execution progress` and `execution result` accept `--reason CODE`, `--message TEXT` and repeatable `--detail KEY=VALUE` with distinct keys.
- `execution result` accepts `--collect-outputs` (Terraform or OpenTofu JSON on stdin) or `--output-values-file FILE` (selected public JSON). Publication requires declared outputs and a base apply with `Verified` or `NoChanges`. `--outputs-sha256 HEX` records evidence for a `Verified` apply with a UID.
- `--outputs-sha256 HEX` records output evidence for a `Verified` apply. It requires a valid SHA-256 and `IACSTACK_WORKFLOW_UID`. Use the collection flags to publish actual values.
- `--collect-execution-data` reads declared public environment variables. Add `--execution-data-json` to interpret all values as JSON. Collection may return `Unavailable`. Inspect the receipt separately.

In the Argo review script the workflow supplies `TOKEN` and `WORK_DIR`. The CLI writes the envelope. The step publishes that file through the approval mapping.

```bash
iacstack approval request --plan-id "$TOKEN" --artifact plan-review-text \
  --ttl 1h --review-file "$WORK_DIR/review.txt"
```

Use `kubectl iacstack plan` and `approve` or `reject` to review and decide. The standalone `approval decide` helper cannot verify the preview bytes required to approve. The sample Argo template maps the file `iacstack-approval-request` to global parameter `approval-request`.

## 3. Publish outputs to Argo

To publish files from the Pod, declare global parameters in `outputs` alongside `container`. Each step exposes the outputs it produces.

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

Use `executionBinding`, `executionProgress`, `authorizationRequest` and `executionResult` in the registry. Argo names are configurable; the files written by CLI v0.8.5 have their own names. The mapping below connects those two parts without changing envelopes or status.

## 4. Authorization-enabled workflow

Human or policy approval decides whether a change is acceptable. The controller grant verifies current execution identity and intent. They are distinct.

For the Argo Quickstarts, place this mapping inside the alias in `workflows`. `controllerClaim` selects `ControllerClaimV1` and `reviewDigest` binds the approval to the preview bytes.

```yaml
contract:
  authorization: true
  controllerClaim: true
  reviewDigest: true
parameters:
  input:
    intent: intent
  output:
    executionBinding: execution-binding
    executionProgress: execution-progress
    authorizationRequest: authorization-request
    executionResult: execution-result
    approvalRequest: approval-request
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

The claim timeout must be positive and at most five minutes. It defaults to 30 seconds.

| Code | Meaning |
| --- | --- |
| 0 | Success; claim write confirmed by API |
| 2 | Invalid command, intent or envelope |
| 3 | Claim rejected by current intent |
| 4 | Claim timeout |
| 5 | Operational failure or ambiguous write |

Never apply when claim exits nonzero. A claim is not a human approval or an infrastructure lock. For `contract.authorization: false`, omit both authorization commands and the authorization output mapping; the controller cannot atomically identify the start of apply and waits for the active attempt to finish.

### How Tekton delivers the same data

The [Tekton examples]({{< relref "/docs/reference/tekton-roles" >}}) use `pipelineRef` with the digest of the admitted Pipeline. The planning Task receives `intent`, `workflow` and `uid` as parameters. The [runner scripts](https://github.com/iacstack/iac-stack-controller/tree/5123a9127b85f82a4cc05403095db8d275a4002f/scripts/runner/tekton) handle delivery.

1. `plan.sh` writes `decision` and `plan-id`. For a change it prepares the review and approval request.
2. `publish.sh` creates the immutable review Secret when needed. `signal.sh` publishes the `signal` result with identity, resolution, decision and any review references.
3. The CustomRun waits for a decision when approval is needed. The mutation step checks the inputs and obtains the claim before changing the target. The script copies `execution-result` to the path for the `result` task result. The workspace holds internal files for the attempt.

## 5. Choose the terminal result

| Outcome | When to use |
| --- | --- |
| NoChanges | Apply plan confirms no change; no mutation is required |
| Verified | Applied and verified change, or verified destroy; claim required when authorization is enabled |
| Blocked | Functional refusal, including invalid target or policy rejection before mutation |
| Cancelled | Deliberate cancellation without starting mutation |

For `NoChanges` and `Verified` the engine must confirm successful completion. A native failure without a functional result is an operational failure; native success without a valid result blocks reconciliation. Publish source resolution before progress, authorization or success. A Blocked result may be published before resolution for input rejection. For destruction, use Verified after verifying absence, not NoChanges.

The workflow owns Git, backend identity and locking, policy, credentials, plan integrity, apply and verification. The controller owns scheduling, attempt exclusivity, reconciliation and contract state.

[Full transport specification](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/docs/iacstack-execution-contract.md) · [CLI implementation guide](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/docs/iacstack-execution-cli.md) · [Create a workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Adopt an existing pipeline]({{< relref "/docs/tutorials/bring-your-own" >}})

## Individual-request UID

For `IaCStackRunRequest`, use the CLI that matches the controller version and set this in the mutation Pod alongside INTENT and WORKFLOW:

```yaml
env:
  - name: IACSTACK_WORKFLOW_UID
    value: "{{workflow.uid}}"
```

The claim checks the concrete Workflow UID and frozen request/base identity. Missing or wrong UID fails closed; never mutate on any nonzero claim result. Individual requests require `contract.authorization: true`, in Continuous and OnDemand; the handshake-free legacy option above does not apply. Retry uses the saved inputs; another request cannot replace the reviewed action. The [operator request commands]({{< relref "/docs/reference/run-requests#submit-and-follow-one-identity" >}}) use the current Kubernetes identity and do not grant approval or target access.

## Operator CLI versus runner CLI

Install the [operator plugin]({{< relref "/docs/getting-started/install-cli" >}}) on your workstation. Use `status` for the current attempt, `steps` to identify a task and `logs --step` to inspect it. For a retained run use `--sequence`. Review with `plan` and bind `approve` or `reject` to `--plan-id`. See [permissions and review storage]({{< relref "/docs/reference/operator-cli" >}}).

## Executor command spelling (v0.8.5)

The grouped commands use the same execution handlers and files as earlier spellings. Use a matching v0.8.5 runner binary with the updated kit revision; earlier pinned kits may keep `resolve`, `progress`, and `result`. The flat aliases `execution-binding`, `execution-progress`, and `execution-result` also work. The wire contract and approval/authorization commands do not change.

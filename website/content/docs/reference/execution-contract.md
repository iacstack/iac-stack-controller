---
title: Execution contract and CLI
weight: 20
---

**Engine boundary in the v0.6.0 candidate**. The transport examples below use Argo. Tekton is experimental and opt-in. It observes intermediate TaskRun results before authorizing Apply. A managed CustomRun waits for the controller's existing approval decision. Verify the sanitized preview against its own digest when required and validate the private saved plan independently. The runner must obtain the required technical claim before mutation. [Architecture]({{< relref "/docs/architecture" >}}) · [Operator API]({{< relref "/docs/reference/iacstack-api" >}})

Configure the controller with a workflow alias, the namespace mode, the template name, the workflow ServiceAccount, and a transport mapping. The controller sends the intent as a JSON parameter. The workflow resolves the actual source and target before supplying result signals.

| Signal | Meaning |
| --- | --- |
| `intent` | Controller input with the stack operation, source, inputs and attempt identity. |
| `execution-binding` | Effective source revision and binding identified by the workflow. |
| `execution-progress` | Optional progress, waiting and drift observations. |
| `authorization-request` | Token associated with the reviewed change when the integration uses authorization. |
| `execution-result` | Functional outcome such as `NoChanges`, `Verified`, `Blocked` or `Cancelled`. |

## Alias mapping keys

| Alias output key | Reference Argo `globalName` |
| --- | --- |
| `executionBinding` | `execution-binding` |
| `executionProgress` | `execution-progress` |
| `authorizationRequest` | `authorization-request` |
| `executionResult` | `execution-result` |

These keys belong to `workflows[].parameters.output`. Map each one to the `globalName` published by the template. `parameters.input.intent` and the separate managed-approval `parameters.output.approvalRequest` remain unchanged. Registry mapping does not rename JSON envelopes, CLI files or persisted status fields.

## Approval and authorization

Human or policy approval decides whether a change is acceptable. The controller checks that the attempt still matches the valid intent. An authorized workflow requests a grant, waits for the matching token and records a claim immediately before apply. The token should identify the exact reviewed change. The workflow remains responsible for verifying the plan artifact and backend binding.

A trusted alias may use `contract.authorization: false`. It omits the authorization request and claim, and the controller observes the active attempt until it ends. Keep direct apply scoped to an appropriate target.

## Use the CLI or bring your own runner

The execution CLI packages the protocol on the workflow side. A custom runner can include the versioned `iacstack` binary and invoke it to read intent, report source and progress, request and claim authorization, and return a result. A workflow may implement the same transport directly. Do not put full plans, state, or secrets in status or workflow parameters.

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [CLI command and transport design](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/execution-cli.md)

For the full command syntax, output mapping, result semantics and claim failure codes, use the [execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}). See the [complete transport specification](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-contract.md) for identity, envelope and lifecycle rules.

## Individual attempts (v0.5.0)

An individual request adds `intent.runRequest` with name, UID, baseIntentHash and overridesHash. The effective intent hash binds this identity and frozen inputs. Both modes require authorization-enabled integration and the compatible v0.5.0 CLI. Set `IACSTACK_WORKFLOW_UID` to Argo `{{workflow.uid}}` in the claim Pod; the controller/CLI reject a mismatched identity. The handshake-free legacy path above is not available for individual requests.

Request status is a projection of its Stack reservation; it is not authorization. A successful operation yields RunSucceeded/Idle, not global base-Stack convergence. The per-attempt `status.execution.resolvedSource` remains a real JSON status field; registry aliases do not rename it. See [requests, limits and recovery]({{< relref "/docs/reference/run-requests" >}}).

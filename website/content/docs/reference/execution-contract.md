---
title: Execution contract and CLI
weight: 20
---

Configure the controller with a workflow alias, the namespace mode, the template name, the workflow ServiceAccount, and a transport mapping. The controller sends the intent as a JSON parameter. The workflow resolves the actual source and target before supplying result signals.

| Signal | Meaning |
| --- | --- |
| `intent` | Controller input with the stack operation, source, inputs and attempt identity. |
| `resolved-source` | Effective source revision and binding identified by the workflow. |
| `execution-state` | Optional progress, waiting and drift observations. |
| `authorization-request` | Token associated with the reviewed change when the integration uses authorization. |
| `execution-result` | Functional outcome such as `NoChanges`, `Verified`, `Blocked` or `Cancelled`. |

## Alias mapping keys

| Alias output key (v0.3.0+) | Legacy key (still accepted) | Reference Argo `globalName` |
| --- | --- | --- |
| `executionBinding` | `resolvedSource` | `resolved-source` |
| `executionProgress` | `state` | `execution-state` |
| `authorizationRequest` | `authorization` | `authorization-request` |
| `executionResult` | `result` | `execution-result` |

These keys belong to the alias registry (`workflows[].parameters.output`), not the WorkflowTemplate. Map them to the Argo `globalName` you publish. If you set both keys in a pair, they must name the same parameter; conflicting names are rejected. Reference names, JSON envelopes and result values are unchanged. `parameters.input.intent` and `parameters.output.approvalRequest` are unchanged.

## Approval and authorization

Human or policy approval decides whether a change is acceptable. The controller checks that the attempt still matches the valid intent. An authorized workflow requests a grant, waits for the matching token and records a claim immediately before apply. The token should identify the exact reviewed change. The workflow remains responsible for verifying the plan artifact and backend binding.

A trusted alias may use `contract.authorization: false`. It omits the authorization request and claim, and the controller observes the active attempt until it ends. Keep direct apply scoped to an appropriate target.

## Use the CLI or bring your own runner

The execution CLI packages the protocol on the workflow side. A custom runner can include the versioned `iacstack` binary and invoke it to read intent, report source and progress, request and claim authorization, and return a result. A workflow may implement the same transport directly. Do not put full plans, state, or secrets in status or workflow parameters.

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [CLI command and transport design](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/execution-cli.md)

For the full command syntax, output mapping, result semantics and claim failure codes, use the [execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}). See the [complete transport specification](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-contract.md) for identity, envelope and lifecycle rules.

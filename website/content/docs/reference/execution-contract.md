---
title: Execution contract and CLI
weight: 20
---

**Engine boundary.** The transport examples below use Argo. Tekton Pipelines is supported in v0.8.5 and requires explicit configuration. It observes intermediate TaskRun results before authorizing Apply. A managed CustomRun waits for the controller's existing approval decision. Verify the sanitized preview against its own digest when required and validate the private saved plan independently. The runner must obtain the required technical claim before mutation. [Architecture]({{< relref "/docs/architecture" >}}) · [Operator API]({{< relref "/docs/reference/iacstack-api" >}})

Configure a static alias or an authorized namespace profile. The controller sends the intent as a JSON parameter. The workflow resolves the actual source and target before supplying result signals. In v0.8.5, [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) identify producers without fixing the graph.

| Signal | Meaning |
| --- | --- |
| `intent` | Controller input with the stack operation, source, inputs and attempt identity. |
| `execution-binding` | Effective source revision and binding identified by the workflow. |
| `execution-progress` | Optional progress, waiting and drift observations. |
| `approval-request` | Plan, expiry, artifact, required fields and preview for managed review. |
| `authorization-request` | Token associated with the reviewed change when the integration uses authorization. |
| `execution-result` | Functional outcome such as `NoChanges`, `Verified`, `Blocked` or `Cancelled`. |

## Execution envelope {#envelope}

These fields describe the JSON delivered by the engine. The examples pass the execution UID separately in `IACSTACK_WORKFLOW_UID`. The platform controls how the envelope reaches the runner and can use its own image or protocol implementation.

| Fields | Purpose |
| --- | --- |
| `workflow`, `intentHash` | Attempt identity repeated in the signals. |
| `pinnedReference`, `binding` | Previous revision and target binding when present. Check both before writing. |
| `intent.namespace`, `stack`, `uid`, `generation`, `revisionAnnotation` | Stack identity at reservation. The remaining field names are also relative to `intent`. |
| `operation`, `deleting` | Action `apply` or `destroy` and stack deletion indicator. |
| `workflowRef`, `sourceRef` | Workflow selection, repository, path and version. |
| `inputs`, `inputRefs`, `inputRefProvenance` | Effective values and provenance of upstream outputs. |
| `outputs`, `executionData` | Public names selected for collection. |
| `runRequest` | Frozen request binding on an individual operation. |

Argo uses global parameters and a review suspension. Tekton delivers `signal` from the plan TaskRun, the decision through a CustomRun and `result` from the apply task. See [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}).

## Attempt inputs

Version 0.8.5 forwards one JSON object in `intent.inputs` for Argo and Tekton. Omitted stack inputs yield `{}`. Existing strings stay strings. A RunRequest replaces approved top-level values before execution. Keep the original envelope, attempt identity and digest for claim and result. [Types and limits]({{< relref "/docs/reference/iacstack-api#json-inputs" >}}) · [Temporary values]({{< relref "/docs/reference/run-requests#typed-replacements" >}})

### Pass data to a tool {#json-files}

These runner fragments illustrate one specific module contract. Run them with Bash and jq in a new private directory after verifying the source and target. The runner receives `INTENT`. This example accepts exactly `enabled` as a boolean and `replicas` as the number 1 or 2. Missing or unexpected fields stop the step.

```bash
set -euo pipefail
umask 077
iacstack intent read | jq -e '
  .intent.inputs
  | select(type == "object")
  | select(keys == ["enabled", "replicas"])
  | select((.enabled | type) == "boolean")
  | select(.replicas == 1 or .replicas == 2)
' > inputs.tfvars.json
```

For an initialized module, choose one plan command. Protect the output. Follow your workflow's saved-plan, approval and claim protocol before any mutation.

```bash
terraform plan -var-file=inputs.tfvars.json
```

```bash
tofu plan -var-file=inputs.tfvars.json
```

For Ansible, use a trusted inventory and playbook that read `deployment.enabled` and `deployment.replicas`. Put validated values under one fixed key. Never accept arbitrary extra variables, connection settings or inventory paths from the request. Review check-mode behavior for every task before running.

This Python script fragment passes variables to the Ansible Runner API. In the [Kind example]({{< relref "/docs/reference/ansible-argo" >}}#events), the project uses the `inputs` key and a callback logs events for each phase.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import ansible_runner

project = Path.cwd()
with TemporaryDirectory() as private:
    run = ansible_runner.run(
        private_data_dir=private,
        project_dir=str(project),
        inventory=str(project / "inventory.ini"),
        playbook="deploy.yml",
        extravars={"deployment": json.loads((project / "inputs.tfvars.json").read_text())},
        cmdline="--check",
        quiet=True,
        suppress_env_files=True,
    )
    if run.rc != 0 or run.status != "successful":
        raise SystemExit(1)
```

Keep these files private and remove them after use. Never evaluate input as shell code. Use the runner's authorized identity to retrieve secrets. The controller neither generates these files nor validates the tool's domain schema.

## Alias mapping keys

| Alias output key | Reference Argo `globalName` |
| --- | --- |
| `executionBinding` | `execution-binding` |
| `executionProgress` | `execution-progress` |
| `approvalRequest` | `approval-request` |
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

## Individual attempts

An individual request adds `intent.runRequest` with name, UID, baseIntentHash and overridesHash. The effective intent hash binds this identity and frozen inputs. Both modes require authorization-enabled integration and a runner CLI compatible with the envelope. Set `IACSTACK_WORKFLOW_UID` to Argo `{{workflow.uid}}` in the claim Pod; the controller/CLI reject a mismatched identity. The handshake-free legacy path above is not available for individual requests.

Request status is a projection of its Stack reservation; it is not authorization. A successful operation yields RunSucceeded/Idle, not global base-Stack convergence. The per-attempt `status.execution.resolvedSource` remains a real JSON status field; registry aliases do not rename it. See [requests, limits and recovery]({{< relref "/docs/reference/run-requests" >}}).

## Optional native outputs and execution data (0.8.5)

Producer:

```yaml
spec:
  outputs: [vpc_id, private_subnet_ids]
  executionData: [ENVIRONMENT, FINDINGS_COUNT]
```

Consumer (same namespace, registered ControllerClaimV1 integration):

```yaml
spec:
  dependsOn:
    - name: network
  inputRefs:
    vpc_id:
      stack: network
      output: vpc_id
```

Output keys are explicit; the runner is not tied to a particular module.
For Terraform/OpenTofu, send public root outputs:

```sh
terraform output -json | iacstack execution result --outcome Verified --collect-outputs
```

Use NoChanges when the native execution verified no change. The CLI selects
declared names marked non-sensitive and preserves JSON types. For another
executor, use `--output-values-file selected.json` with a public selected JSON
object. No opted-in names means no output receipt. The existing outputs
fingerprint remains distinct.

For explicitly declared execution data from any workflow, use
`iacstack execution result --outcome Verified --collect-execution-data`. Add
`--execution-data-json` only when all present selected environment values
are deliberately formatted as JSON. The default preserves strings exactly.
Missing variables are omitted; empty strings are present. Combine collection
flags in one result if needed. The values are informational and not
authorization or execution inputs. An allowlist-only edit does not trigger
an Apply; the next normal attempt uses the new list.

Optional collection failure produces unavailable evidence without changing
the functional outcome. Only declare non-sensitive public information:
status and native result parameters are visible to their existing readers.
Never log raw output JSON. Each selected map is bounded at 2 KiB and the
whole result at 4 KiB. Native output collection reads at most 64 KiB of stdin.


If both public collections are explicitly enabled in the intent and the workflow has verified the actual apply, the same result invocation can collect both:

```sh
terraform output -json | iacstack execution result --outcome Verified --collect-outputs --collect-execution-data
```

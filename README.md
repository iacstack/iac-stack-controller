# IaC Stack Controller


<img src="website/static/brand/logo.svg" alt="IaC Stack Controller" width="560" />

[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![Latest release](https://img.shields.io/github/v/release/iacstack/iac-stack-controller)](https://github.com/iacstack/iac-stack-controller/releases/latest) [![Pre-1.0](https://img.shields.io/badge/status-pre--1.0-orange.svg)](https://github.com/iacstack/iac-stack-controller/releases/latest)

**Infrastructure orchestration on Kubernetes** · v0.8.0

[Run on demand](website/content/docs/operations/orchestration.md#run-on-demand) · [Monitor and repair drift](website/content/docs/operations/orchestration.md#monitor-and-repair-drift)

**Orquestração de infraestrutura no Kubernetes** · v0.8.0

[Executar sob demanda](website/content/docs/operations/orchestration.pt-br.md#executar-sob-demanda) · [Monitorar e corrigir drift](website/content/docs/operations/orchestration.pt-br.md#monitorar-e-corrigir-drift)

[Generate a native workflow](docs/generate-workflow.md) · [Gerar um workflow nativo](docs/generate-workflow.pt-BR.md)

[Local integration kit](examples/orchestration/v1/README.md) · [Consumer contract](docs/design/rfc-011-consumer-compatibility.md)

> Download the matching [v0.8.0 release assets](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) before starting.

IaC Stack is a Kubernetes controller that orchestrates provisioning with Terraform and OpenTofu, configuration with Ansible, and routines triggered on a schedule or through the API.

Reuse your modules and state backend. Each registered workflow owns its tools, policies and approvals. The controller owns scheduling and status; external callers can request reconciliation through Kubernetes, not approve a change by sending an event.

**Official website: [iacstack.io](https://iacstack.io/)** · [Documentation](https://iacstack.io/docs/) · [Releases](https://github.com/iacstack/iac-stack-controller/releases)

## Start here · Comece aqui

Review a plain-text plan with `kubectl iacstack` and approve or reject it before apply. Use the v0.8.0 [standalone plugin](website/content/docs/getting-started/install-cli.md), chart and runner. Stop if any matching asset is missing.

### Argo Workflows

| Quickstart | What you will create | Português |
| --- | --- | --- |
| [Kind · PVC](website/content/docs/getting-started/quickstart.md) | ServiceAccount with OpenTofu | [Kind · PVC](website/content/docs/getting-started/quickstart.pt-br.md) |
| [Kubernetes · PVC](website/content/docs/getting-started/quickstart-kubernetes.md) | ServiceAccount with OpenTofu | [Kubernetes · PVC](website/content/docs/getting-started/quickstart-kubernetes.pt-br.md) |
| [EKS · S3](website/content/docs/eks-labs/s3.md) | AWS security group with Terraform | [EKS · S3](website/content/docs/eks-labs/s3.pt-br.md) |

### Tekton Pipelines

| Quickstart | What you will create | Português |
| --- | --- | --- |
| [Kind · PVC](website/content/docs/getting-started/tekton-kind.md) | ServiceAccount with OpenTofu | [Kind · PVC](website/content/docs/getting-started/tekton-kind.pt-br.md) |
| [Kubernetes · PVC](website/content/docs/getting-started/tekton-kubernetes.md) | ServiceAccount with OpenTofu | [Kubernetes · PVC](website/content/docs/getting-started/tekton-kubernetes.pt-br.md) |
| [EKS · S3](website/content/docs/getting-started/tekton-eks.md) | AWS security group with Terraform | [EKS · S3](website/content/docs/getting-started/tekton-eks.pt-br.md) |

Argo is the default. Tekton is supported and needs explicit configuration and [platform setup](website/content/docs/getting-started/tekton-setup.md). EKS uses S3 state and real AWS resources; charges apply.

[Compare os seis Quickstarts](https://iacstack.io/pt-br/docs/getting-started/).

## Migration from v0.6.0

Version 0.8.0 adds [native JSON inputs](docs/api-reference.md#native-json-inputs) and typed [RunRequest overrides](docs/run-request-api.md).

A v0.8 inclui [inputs JSON nativos](website/content/docs/reference/iacstack-api.pt-br.md) e [overrides tipados](website/content/docs/reference/run-requests.pt-br.md).

The [v0.8.0 migration guide](website/content/docs/operations/helm-lifecycle.md) covers schema updates, static aliases, native profiles and rollback limits. Version 0.6.0 introduced [periodic remediation windows, delegated retry and dependency checks](website/content/docs/reference/qualification-v060.md) ([português](website/content/docs/reference/qualification-v060.pt-br.md)). Argo remains the default. [Tekton](examples/tekton/README.md) is supported and opt-in in v0.8.0. The v0.7 design lets platform authors mark evidence producers in their own Pipeline graph. See [task roles](website/content/docs/reference/tekton-roles.md) and [papéis das tarefas](website/content/docs/reference/tekton-roles.pt-br.md). A Tekton-only installation needs Tekton Pipelines and the controller, with no Argo dependency. Upgrade all seven CRDs before upgrading Helm.

[Architecture and ownership](docs/architecture.md) · [Implementation and adapters](docs/implementation-architecture.md) · [Seven-resource API](docs/api-reference.md)

## What a stack looks like

The [existing Kubernetes](website/content/docs/getting-started/quickstart-kubernetes.md) and [Kind](website/content/docs/getting-started/quickstart.md) guides use the Argo WorkflowTemplate by its exact name. This stack selects `iacstack-kind-review` and sets the message that OpenTofu will write to the `hello-stack` ServiceAccount annotation after approval.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: hello-stack
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/kind-lab/pvc-module
    version: 8066f4d95788f123340573ea6a6625a5b0f03921
  workflowRef:
    name: iacstack-kind-review
  inputs:
    message: Hello from Kind
  lifecycle:
    deletionPolicy: Retain
```

Use the [operator plugin](website/content/docs/reference/operator-cli.md) to check status. Their shared template embeds the review text in the Workflow. Reviewers use Kubernetes access for this example.

```sh
kubectl iacstack status hello-stack -n platform-system
```

After approval and verification, expect these fields.

```text
STACK                platform-system/hello-stack
STATE                ready
REASON               Verified
```

The status command reads Kubernetes resources without requiring read access to Argo Workflows.

<details>
<summary>See the JSON for scripts and integrations</summary>

```sh
kubectl iacstack status hello-stack -n platform-system -o json
```

Example excerpt after the stack is verified, with no reconcile request present:

```json
{
  "namespace": "platform-system",
  "name": "hello-stack",
  "state": "ready",
  "reason": "Verified",
  "observedAt": "2026-01-01T00:02:00Z",
  "requestReadStatus": "NotFound",
  "request": { "state": "NotFound" }
}
```

`observedAt` is when the CLI read the stack, not when the stack last changed. `requestReadStatus` distinguishes a missing request (`NotFound`) from a request the caller cannot read (`Forbidden`). See the [status contract](docs/reconciliation-triggers.md#public-status-contract) for all fields and exit codes.

</details>

## What is IaC Stack Controller?

IaC Stack Controller manages the operational lifecycle around an `IaCStack`, from the first provisioning request to Day-2 operations. The stack declares intent, the Go controller coordinates eligible runs and tracks outcomes, and the selected engine orchestrates the registered pipeline. Argo Workflows is the default. The workflow defines its stages, policies, approvals, and tools.

### The problem it solves

Terraform and OpenTofu can apply a change. A pipeline run alone doesn't keep track of whether the infrastructure still matches what a team requested. An internal platform also needs a common way for teams to request infrastructure and see the result without each team operating its own automation.

You can bring an existing Terraform or OpenTofu pipeline into continuous reconciliation by adapting its execution steps to Argo Workflows. Teams declare infrastructure in Git or through the Kubernetes API and follow its status on the `IaCStack`. The platform team keeps its modules, state backend, and rules for how changes are planned, reviewed, and applied.

## How it works

This walkthrough uses the default Argo integration. A human decision and a technical claim serve different purposes. Always verify the approved plan, effective identity, target and backend before mutation.

![An IaCStack goes from the Kubernetes API through the controller and Argo to Terraform or OpenTofu. Argo reports the execution result, the controller updates the stack status, and drift checks bring the stack back through the same loop.](docs/diagrams/continuous-reconciliation.svg)

1. **Declare the desired state.** An `IaCStack` points to the module and revision, supplies inputs, and selects a definition in an authorized namespace or a static alias. The controller watches the stack and starts an eligible run in Argo.
2. **Run the pipeline and report the result.** Argo starts the runner from your `WorkflowTemplate`. Your scripts run the tools selected by the workflow, and the `iacstack` CLI helps pass execution results back through Argo. The controller reflects the outcome in the stack status.
3. **Keep reconciling after apply.** Changes to the declaration can trigger a new run. If drift checks are configured, the controller also starts runs to compare the actual infrastructure with the desired state. The workflow decides whether to correct drift directly, require approval before applying the correction, or report it without applying.

### Operate stacks from the terminal

Start with `kubectl iacstack status STACK -n NAMESPACE` to see the recorded attempt and any reconcile request. It needs no Argo read permission; use `-o json` for scripts. Then use `kubectl iacstack` to discover workflow steps, read logs and artifacts, review the plan, and approve it by ID in a workflow configured for managed approval. The native engine UI is optional for these operations. Custom steps can publish their own artifacts, including policy reports. See the [managed-approval reference](docs/managed-approval.md) for setup and permissions.

### From intent to EC2 in 42 seconds

[![Silent animation: an IaCStack references a versioned Terraform module, provisions an EC2 instance, and reconciles drift after an AWS tag changes outside the pipeline.](docs/media/ec2-reconciliation.gif)](https://iacstack.io/docs/how-it-works/#reconciliation-demo)

[Play or pause the MP4 on the documentation site](https://iacstack.io/docs/how-it-works/#reconciliation-demo) · [See the complete execution flow](https://iacstack.io/docs/how-it-works/)

## Install and create a stack

For a first stack, follow one of the [manual approval guides](#start-here--comece-aqui) above. The [Helm guide](https://iacstack.io/docs/getting-started/helm/) explains how to install chart `0.8.0` from `oci://ghcr.io/iacstack/charts/iacstack-controller`. Use controller and runner images tagged `v0.8.0`. For automatic apply, use a separate [Kind lab](website/content/docs/kind-labs/direct-apply.md).

[OnDemand requests](https://iacstack.io/docs/tutorials/ondemand-day2/) run individual operations without editing the base stack. [Fleet observability](https://iacstack.io/docs/operations/observability/) adds an optional Prometheus/Grafana view; these tools are not dependencies of the default controller installation.

Workflow registrations use `executionBinding`, `executionProgress`, `authorizationRequest` and `executionResult` under `workflows[].parameters.output`. Map them to the template’s published Argo outputs; `intent` and managed `approvalRequest` keep their roles. See the [execution contract](docs/iacstack-execution-contract.md).

## Hands-on scenarios

**Kind** needs no AWS account or local image build. The optional **EKS** guides describe Terraform exercises in an AWS sandbox. Review identities, backend ownership and costs before using cloud resources.

| Scenario | What you'll see | Kind | EKS |
| --- | --- | --- | --- |
| Managed manual approval | Review the exact plan before apply. | [Kind quickstart](website/content/docs/getting-started/quickstart.md) | [EKS quickstart](website/content/docs/eks-labs/s3.md) |
| Direct apply | Automatically apply a change in a separate lab. | [Kind labs](https://iacstack.io/docs/labs/) | [Direct apply](https://iacstack.io/docs/eks-labs/direct-apply/) |
| Native Argo approval | Explore the separate approval flow and optional HTML report on EKS. | [Argo approval](https://iacstack.io/docs/kind-labs/#1-manual-approval) | [HTML plan review](https://iacstack.io/docs/eks-labs/manual-approval/) |
| OPA governance | Evaluate the plan against a Rego policy and act on the decision. | [OPA governance](https://iacstack.io/docs/kind-labs/#2-opa-governance) | [OPA governance](https://iacstack.io/docs/eks-labs/opa-governance/) |

[Test drift after manual approval](website/content/docs/tutorials/manual-drift.md) · [Submit a RunRequest](website/content/docs/tutorials/manual-run-request.md) · [Install on an existing Kubernetes cluster](https://iacstack.io/docs/getting-started/helm/)

## Bring your own pipeline

Keep your modules, state backend, and execution scripts. Adapt the steps to an Argo `WorkflowTemplate`, publish it within an authorized native profile or register a static alias, and publish results with the `iacstack` CLI or the execution contract directly. With the Tekton adapter, you can pin a Pipeline spec. Both paths implement the same contract. A GitHub Actions workflow requires adaptation. For existing infrastructure, verify state ownership, locking, and execution identity before transferring control.

[Create or adapt a workflow](https://iacstack.io/docs/tutorials/create-workflow/) · [Execution contract](docs/iacstack-execution-contract.md) · [API reference](docs/api-reference.md) · [Helm chart](charts/iacstack-controller/)

## Project and community

**Pre-1.0.** Do not assume production readiness or API stability. Use [GitHub Issues](https://github.com/iacstack/iac-stack-controller/issues) for feedback and bug reports, or the private channel in [SECURITY.md](SECURITY.md) for vulnerabilities.

[Contributing](CONTRIBUTING.md) · [Development quickstart](docs/development-quickstart.md) · [Changelog](CHANGELOG.md) · [Release process](RELEASE_PROCESS.md) · [Governance](GOVERNANCE.md) · [Code of conduct](CODE_OF_CONDUCT.md)

Project-authored source in this revision is licensed under [Apache-2.0](LICENSE). Earlier Apache-2.0 and AGPL-3.0-only grants remain unchanged; this does not relabel old releases or third-party content. See [licensing scope and source distribution](docs/licensing.md). Bundled engines and dependencies retain their own licenses; the Terraform runner includes BUSL-1.1 Terraform. See [third-party notices](THIRD_PARTY_NOTICES.md). IaC Stack Controller is an independent open-source project.

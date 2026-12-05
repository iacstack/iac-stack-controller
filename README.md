# IaC Stack Controller


<img src="website/static/brand/logo.svg" alt="IaC Stack Controller" width="560" />

[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![Early alpha](https://img.shields.io/badge/status-early%20alpha-orange.svg)](CHANGELOG.md)

**Kubernetes reconciliation for your Terraform and OpenTofu workflows.**

**Official website: [iacstack.io](https://iacstack.io/)** · [Documentation](https://iacstack.io/docs/) · [Releases](https://github.com/iacstack/iac-stack-controller/releases)

## What is IaC Stack Controller?

IaC Stack Controller is a **Kubernetes controller written in Go** that manages the lifecycle of Terraform and OpenTofu stacks. It uses Argo Workflows to run your pipeline, from the first provisioning request declared in an `IaCStack` to ongoing reconciliation, including drift checks when configured.

### The problem it solves

Terraform and OpenTofu can apply a change. A pipeline run alone doesn't keep track of whether the infrastructure still matches what a team requested. An internal platform also needs a common way for teams to request infrastructure and see the result without each team operating its own automation.

You can bring an existing Terraform or OpenTofu pipeline into continuous reconciliation by adapting its execution steps to Argo Workflows. Teams declare infrastructure in Git or through the Kubernetes API and follow its status on the `IaCStack`. The platform team keeps its modules, state backend, and rules for how changes are planned, reviewed, and applied.

## How it works

![An IaCStack goes from the Kubernetes API through the controller and Argo to Terraform or OpenTofu. Argo reports the execution result, the controller updates the stack status, and drift checks bring the stack back through the same loop.](docs/diagrams/continuous-reconciliation.svg)

1. **Declare the desired state.** An `IaCStack` points to the module and revision, supplies inputs, and selects a registered workflow alias. The controller watches the stack and starts an eligible run in Argo.
2. **Run the pipeline and report the result.** Argo starts the runner from your `WorkflowTemplate`. Your scripts run Terraform or OpenTofu, and the `iacstack` CLI helps pass execution results back through Argo. The controller reflects the outcome in the stack status.
3. **Keep reconciling after apply.** Changes to the declaration can trigger a new run. If drift checks are configured, the controller also starts runs to compare the actual infrastructure with the desired state. The workflow decides whether to correct drift directly, require approval before applying the correction, or report it without applying.

### Operate stacks from the terminal

The alpha.3 candidate adds a terminal workflow for discovering workflow steps, reading logs and artifacts, reviewing the plan, and approving the exact plan by ID. Argo Workflows still runs the pipeline, but you don't need to open its UI for these operations. Custom steps can publish their own artifacts, including policy reports. The quickstart below still points to the published alpha.2.

### From intent to EC2 in 38 seconds

[![Silent animation: an IaCStack provisions an EC2 instance, an AWS tag changes outside the pipeline, and the workflow reconciles it according to policy.](docs/media/ec2-reconciliation.gif)](https://iacstack.io/docs/how-it-works/#reconciliation-demo)

[Play or pause the MP4 on the documentation site](https://iacstack.io/docs/how-it-works/#reconciliation-demo) · [See the complete execution flow](https://iacstack.io/docs/how-it-works/)

## Install and create a stack

Use a **disposable Linux/amd64 Kubernetes cluster** with your current context pointing to it, and run these commands in one Bash session with Helm, kubectl, and curl. To create a fresh local cluster or clean up afterward, follow the [Kind quickstart](https://iacstack.io/docs/getting-started/quickstart/).

**1. Install Argo Workflows** if it isn't already watching `argo-workflows`.

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
```

**2. Install the controller and register the direct workflow.** The example values map the `direct` alias to the included WorkflowTemplate and ServiceAccount.

```bash
curl -fsSL https://iacstack.io/examples/download-quickstart.sh -o download-quickstart.sh &&
  bash download-quickstart.sh || exit 1
cd quickstart

helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 \
  --namespace platform-system --create-namespace --values controller-config.yaml \
  --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
```

**3. Apply the workflow bundle and submit your first intent.** The bundle includes the template, scripts, and runner permissions. [`stack.yaml`](website/static/examples/quickstart/stack.yaml) selects `direct` and passes a message to the module.

```bash
kubectl kustomize . > workflow-bundle.yaml &&
  sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-opentofu:v0.1.0-alpha.2|" \
    workflow-bundle.yaml > workflow-release.yaml || exit 1
kubectl apply -f workflow-release.yaml
kubectl apply -f stack.yaml
kubectl -n platform-system wait --for=condition=Ready iacstack/hello-stack --timeout=5m
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}{"\n"}'
```

You should see `Hello from IaCStack`. The [Kind quickstart](https://iacstack.io/docs/getting-started/quickstart/) shows how to change the message and watch the controller reconcile it.

## Hands-on scenarios

**Kind** needs no AWS account or local image build. **EKS** demonstrates the same three execution patterns with Terraform in an AWS sandbox.

| Scenario | What you'll see | Kind | EKS |
| --- | --- | --- | --- |
| Direct apply | Validate, plan, and apply without an approval or policy gate. | [Quickstart](https://iacstack.io/docs/getting-started/quickstart/) | [Direct apply](https://iacstack.io/docs/eks-labs/direct-apply/) |
| Manual approval | Pause after plan so a reviewer can approve or reject. No OPA. | [Manual approval](https://iacstack.io/docs/kind-labs/#1-manual-approval) | [Manual approval](https://iacstack.io/docs/eks-labs/manual-approval/) |
| OPA governance | Evaluate the plan against a Rego policy and act on the decision. | [OPA governance](https://iacstack.io/docs/kind-labs/#2-opa-governance) | [OPA governance](https://iacstack.io/docs/eks-labs/opa-governance/) |

[Try drift detection with Kind](https://iacstack.io/docs/kind-labs/#3-change-a-configmap-outside-the-workflow) · [Install on an existing Kubernetes cluster](https://iacstack.io/docs/getting-started/helm/)

## Bring your own pipeline

Keep your modules, state backend, and execution scripts. Adapt the steps to an Argo `WorkflowTemplate`, register it under an alias, and publish results with the `iacstack` CLI or the execution contract directly. Argo Workflows is the supported engine today; you can't import a GitHub Actions workflow as-is. For existing infrastructure, verify state ownership, locking, and execution identity before transferring control.

[Create or adapt a workflow](https://iacstack.io/docs/tutorials/create-workflow/) · [Execution contract](docs/iacstack-execution-contract.md) · [API reference](docs/api-reference.md) · [Helm chart](charts/iacstack-controller/)

## Project and community

**Early alpha.** Do not assume production readiness or API stability. Use [GitHub Issues](https://github.com/iacstack/iac-stack-controller/issues) for feedback and bug reports, or the private channel in [SECURITY.md](SECURITY.md) for vulnerabilities.

[Contributing](CONTRIBUTING.md) · [Development quickstart](docs/development-quickstart.md) · [Changelog](CHANGELOG.md) · [Release process](RELEASE_PROCESS.md) · [Governance](GOVERNANCE.md) · [Code of conduct](CODE_OF_CONDUCT.md)

Project-authored code is licensed under [Apache-2.0](LICENSE). Bundled engines and dependencies retain their own licenses; the Terraform runner includes BUSL-1.1 Terraform. See [third-party notices](THIRD_PARTY_NOTICES.md). IaC Stack Controller is an independent open-source project.

# IaC Stack Controller


<img src="website/static/brand/logo.svg" alt="IaC Stack Controller" width="560" />

[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![Early alpha](https://img.shields.io/badge/status-early%20alpha-orange.svg)](CHANGELOG.md)

**Kubernetes reconciliation for your Terraform and OpenTofu workflows.**

**Official website: [iacstack.io](https://iacstack.io/)** · [Documentation](https://iacstack.io/docs/) · [Releases](https://github.com/iacstack/iac-stack-controller/releases)

## What is IaC Stack Controller?

Terraform and OpenTofu can apply a change. A pipeline run alone doesn't keep track of whether the infrastructure still matches what a team requested. An internal platform also needs a common way for teams to request infrastructure and see the result without each team operating its own automation.

IaC Stack Controller adds that lifecycle to Kubernetes. Teams declare infrastructure as an `IaCStack` from Git or through the Kubernetes API and follow its status there. The platform team keeps its modules, state backend, and rules for how changes are planned, reviewed, and applied.

## How it works

![IaCStack intent flows through the controller and Argo Workflows to Terraform or OpenTofu. The controller reports the result in the stack status.](docs/diagrams/architecture.svg)

1. **Declare what you want.** An `IaCStack` specifies the module and revision, inputs, and workflow alias.
2. **Let the controller decide when to run.** It watches the stack and starts an eligible execution from the registered Argo `WorkflowTemplate` after a change or when a configured drift check is due.
3. **Run your pipeline.** Argo starts the runner. Your scripts run Terraform or OpenTofu. The `iacstack` CLI helps read the intent and publish the result through Argo.
4. **Follow the result.** The controller updates the stack status. Your workflow owns human approval, policy decisions, and what to do if it detects drift.

[See the complete execution flow](https://iacstack.io/docs/how-it-works/)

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

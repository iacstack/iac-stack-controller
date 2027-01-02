# IaC Stack Controller

<img src="website/static/brand/logo.svg" alt="IaC Stack Controller" width="560" />

[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![Latest release](https://img.shields.io/github/v/release/iacstack/iac-stack-controller)](https://github.com/iacstack/iac-stack-controller/releases/latest) [![Pre-1.0](https://img.shields.io/badge/status-pre--1.0-orange.svg)](https://github.com/iacstack/iac-stack-controller/releases/latest)

**Kubernetes-native infrastructure orchestration**

IaC Stack is **your open-source control plane for infrastructure as code**. Declare what you need in Kubernetes. Follow each change from request to verification on Argo Workflows or Tekton Pipelines.

- **[Terraform and OpenTofu](https://iacstack.io/docs/tutorials/bring-your-own/)** · Review the plan, approve the apply and schedule drift checks and reconciliation.
- **[Ansible](https://iacstack.io/docs/tutorials/ansible/)** · Reuse a playbook to configure Nginx and verify its HTTP response.
- **[Bash and AWS CLI](https://iacstack.io/docs/tutorials/day2-scripts/)** · Turn a Day 2 task like collecting an EC2 inventory into a repeatable operation.

With Controller and CRDs v0.9.2, use `iacstack.io/v1beta1` for [the seven core resources](docs/api-reference.md). The optional `IaCStackComposition` also uses beta. Only beta stores new writes. Alpha remains served for compatibility. [Install the chart](charts/iacstack-controller/README.md).

Start with one workflow. Add approval rules, dashboards and self-service as your team needs them.

**[Run your first stack locally](https://iacstack.io/docs/getting-started/quickstart/)** · **[Teste em português](https://iacstack.io/pt-br/docs/getting-started/quickstart/)** · [Bring an existing workflow](https://iacstack.io/docs/tutorials/bring-your-own/) · [Latest release](https://github.com/iacstack/iac-stack-controller/releases/latest)

**[Controller and CLI v0.9.2](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.2)** · [Your first Composition on Kind](https://iacstack.io/docs/getting-started/composition-kind/) · [Sua primeira Composition no Kind](https://iacstack.io/pt-br/docs/getting-started/composition-kind/)

One catalog request creates two Stacks. Change NGINX, trace the drift to the affected child, and confirm the other Stack did not run again. [Existing installations and rollback](docs/adr/0043-beta-new-installations.md).

### Earlier releases

**[Controller v0.9.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0)** · [Request a composition and check output impact](docs/platform-090-en.md) · [Peça uma composição e consulte o impacto das saídas](docs/platform-090-pt-br.md)

The new paths are opt-in. The Kind validation covers Argo and Tekton with Terraform and OpenTofu. It does not establish EKS or integrated portal support. For the [0.8.7 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.7), see [beta migration](docs/beta-087-en.md) and [migração em português](docs/beta-087-pt-br.md).

## Start here · Comece aqui

**Kind + Argo Workflows**. [Deploy NGINX with Terraform](https://iacstack.io/docs/getting-started/quickstart/) on a local cluster. Approve the plan, open the page and scale the deployment from two replicas to five. Review and approve the drift correction back to two. No cloud account required.

**Primeira vez?** O IaC Stack reúne pedidos, aprovações e resultados da sua automação no Kubernetes. Comece com **Kind + Argo Workflows**. No [guia de NGINX com Terraform](https://iacstack.io/pt-br/docs/getting-started/quickstart/), aprove a criação, abra a página e altere o número de réplicas de duas para cinco. Revise e aprove a correção para voltar a duas.

| Environment | Argo Workflows | Tekton Pipelines | Result |
| --- | --- | --- | --- |
| Kind or existing test cluster · PVC | [EN](https://iacstack.io/docs/getting-started/quickstart/) · [PT-BR](https://iacstack.io/pt-br/docs/getting-started/quickstart/) | [EN](https://iacstack.io/docs/getting-started/tekton-kind/) · [PT-BR](https://iacstack.io/pt-br/docs/getting-started/tekton-kind/) | NGINX with Terraform and replica drift |
| Kind · Ansible | [EN](https://iacstack.io/docs/getting-started/ansible-kind/) · [PT-BR](https://iacstack.io/pt-br/docs/getting-started/ansible-kind/) | [EN](https://iacstack.io/docs/getting-started/ansible-kind/?engine=tekton) · [PT-BR](https://iacstack.io/pt-br/docs/getting-started/ansible-kind/?engine=tekton) | Configure the NGINX home page and repair file drift |
| EKS · S3 | [EN](https://iacstack.io/docs/eks-labs/s3/) · [PT-BR](https://iacstack.io/pt-br/docs/eks-labs/s3/) | [EN](https://iacstack.io/docs/getting-started/tekton-eks/) · [PT-BR](https://iacstack.io/pt-br/docs/getting-started/tekton-eks/) | Private S3 bucket with Terraform |

Argo Workflows is the default. Argo CD and Flux are optional ways to deliver the manifest. Tekton runs independently. The EKS lab uses Pod Identity and a private S3 state bucket. EKS uses a real AWS account and can incur charges.

## What needs my attention?

In the v0.9.2 Kind example, check the Stack during drift correction.

```sh
kubectl get iacstack web-stack -n iacstack-quickstart
```

```text
NAME          STATUS             APPROVAL   DRIFT      NEXT ACTION   AGE
web-stack     Awaiting approval  Pending    Detected   Review plan   5m
```

Review the three additions and approve the exact plan ID. Verify the NGINX page, change the replica count and review the drift correction. [Use your own runner](https://iacstack.io/docs/tutorials/custom-runner/) to add tools or plugins while preserving the workflow contract.

## How it works

![Kubernetes holds intent and status. The controller coordinates Argo Workflows or Tekton Pipelines. The runner uses your tools and accesses the state backend.](docs/diagrams/architecture.svg)

1. **Connect a workflow.** The platform team registers a trusted `WorkflowTemplate` or `Pipeline`. Its runner reads the requested inputs and reports results through a shared [execution contract](https://iacstack.io/docs/reference/execution-contract/).
2. **Declare a stack.** A team selects that workflow and supplies inputs in an `IaCStack`. A `Continuous` stack can start immediately. An `OnDemand` stack waits for a RunRequest.
3. **Follow the work.** Inspect steps, review plans and check the outcome with `kubectl iacstack`. A later drift check can reveal a change made outside the workflow.

### From intent to EC2 in 42 seconds

[![Silent animation: an IaCStack references a versioned Terraform module, provisions an EC2 instance, and reconciles drift after an AWS tag changes outside the pipeline.](docs/media/ec2-reconciliation.gif)](https://iacstack.io/docs/how-it-works/#reconciliation-demo)

[Play or pause the MP4 on the documentation site](https://iacstack.io/docs/how-it-works/#reconciliation-demo) · [See the complete execution flow](https://iacstack.io/docs/how-it-works/)

## Build on your first workflow

| Goal | Guide |
| --- | --- |
| Try a follow-up change on Kind | [Repair drift](https://iacstack.io/docs/tutorials/manual-drift/) · [Submit a RunRequest](https://iacstack.io/docs/tutorials/manual-run-request/) |
| Control when repairs can start | [Cron, intervals and remediation windows](https://iacstack.io/docs/tutorials/reconciliation-triggers/) · [Guia em português](https://iacstack.io/pt-br/docs/tutorials/reconciliation-triggers/) |
| Use a public output as an input | [Stack references and execution metadata](docs/api-reference.md#public-outputs-and-execution-metadata) |
| Pass a typed input for one run | [RunRequest API](docs/run-request-api.md) · [OnDemand example](examples/day2-ondemand/README.md) |
| Generate and validate locally | [Generate a workflow](docs/generate-workflow.md) · [Gerar em português](docs/generate-workflow.pt-BR.md) · [Tekton task roles](https://iacstack.io/docs/reference/tekton-roles/) · [Integration kit](examples/orchestration/v1/README.md) |
| Find stacks that need attention | [Fleet dashboard in Grafana](https://iacstack.io/docs/tutorials/fleet-dashboard/) · [Diagnose a stack](https://iacstack.io/docs/operations/troubleshooting/#stack-status) |
| Read operational status in v0.9.2 | [English](website/content/docs/reference/operator-cli.md#operational-status) · [Português](website/content/docs/reference/operator-cli.pt-br.md#operational-status) · [Fields, migration and consumer examples](docs/operational-status-v0.9.1.md) |
| Offer self-service | [Backstage reference architecture](https://iacstack.io/docs/reference-architectures/patterns/self-service/) · [GitOps](https://iacstack.io/docs/tutorials/sync-from-git/) |
| Operate or upgrade | [CLI](https://iacstack.io/docs/reference/operator-cli/) · [Managed approvals](docs/managed-approval.md) · [Observability](https://iacstack.io/docs/operations/observability/) · [Helm and CRDs](https://iacstack.io/docs/operations/helm-lifecycle/) |
| Understand the implementation | [Architecture](docs/architecture.md) · [Engine adapters](docs/implementation-architecture.md) · [Execution contract](docs/iacstack-execution-contract.md) · [API](docs/api-reference.md) |

## Project and community

**Pre-1.0.** Do not assume production readiness or API stability. Use [GitHub Issues](https://github.com/iacstack/iac-stack-controller/issues) for feedback and bug reports, or the private channel in [SECURITY.md](SECURITY.md) for vulnerabilities.

[Contributing](CONTRIBUTING.md) · [Development quickstart](docs/development-quickstart.md) · [Changelog](CHANGELOG.md) · [Release process](RELEASE_PROCESS.md) · [Governance](GOVERNANCE.md) · [Code of conduct](CODE_OF_CONDUCT.md)

Project-authored source in this revision is licensed under [Apache-2.0](LICENSE). Earlier Apache-2.0 and AGPL-3.0-only grants remain unchanged. This does not relabel old releases or third-party content. See [licensing scope and source distribution](docs/licensing.md). Bundled engines and dependencies retain their own licenses. The Terraform runner includes BUSL-1.1 Terraform. See [third-party notices](THIRD_PARTY_NOTICES.md). IaC Stack Controller is an independent open-source project.

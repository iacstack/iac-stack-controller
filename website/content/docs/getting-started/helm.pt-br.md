---
title: Instalação com Helm
description: Instale o controller por um chart OCI e configure um workflow em um cluster com Argo.
weight: 10
---

O Argo Workflows precisa estar instalado. O chart do IaC Stack Controller instala o controller, sua configuração, o CRD da IaCStack e as permissões nos namespaces configurados. Os WorkflowTemplates, as imagens dos runners e as ServiceAccounts de execução são definidos à parte.

Os comandos usam a release alpha `v0.1.0-alpha.1` e seu chart OCI correspondente. As imagens da release são destinadas a Linux/amd64. Use Helm 3 ou superior, kubectl, curl e um shell compatível com Bash. Para um laboratório completo em um cluster descartável, siga [Primeiros passos]({{< relref "/docs/getting-started" >}}). Para builds locais, consulte a [suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}).

## 1. Confira a instalação do Argo

Selecione o contexto Kubernetes correto. Confirme que o controller do Argo observa o namespace onde o workflow vai rodar. Nos valores do quickstart, esse namespace é `argo-workflows`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
```

Se precisar instalar o Argo, siga a [etapa de instalação do Argo em Primeiros passos]({{< relref "/docs/getting-started#1-instale-o-argo-workflows" >}}).

## 2. Instale o chart com os valores do workflow direto

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.1.0-alpha.1
APP_VERSION=v0.1.0-alpha.1

mkdir -p quickstart
cd quickstart
{{< quickstart-assets "controller-config.yaml,workflow.yaml,stack.yaml" >}}

helm upgrade --install iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --create-namespace --values controller-config.yaml \
  --wait --timeout 4m
```

Para usar seu próprio workflow, declare cada alias em `workflows` com namespace, template, ServiceAccount e os [outputs do contrato]({{< relref "/docs/reference/execution-contract" >}}). Crie os namespaces de destino antes. O chart dá acesso ao namespace das stacks e a cada namespace de execução cadastrado. Ao cadastrar vários workflows, indique em `defaultWorkflow` o alias usado por stacks sem `spec.workflowRef.name`.

## 3. Rode o workflow direto

```bash
sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|" workflow.yaml |
  kubectl apply -f -
kubectl apply -f stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

Quando a stack estiver pronta, encerre o watch e confira o recurso.

```bash
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

A saída deve ser `Hello from IaCStack`. Para Terraform, use a imagem `ghcr.io/iacstack/iacstack-runner-terraform:$APP_VERSION` e defina `IAC_ENGINE` como `terraform` no arquivo do workflow antes de aplicá-lo.

O exemplo aplica automaticamente no namespace de laboratório. Ao terminar, exclua o cluster Kind descartável ou consulte o [guia de atualização e desinstalação]({{< relref "/docs/operations/helm-lifecycle" >}}) para clusters compartilhados.

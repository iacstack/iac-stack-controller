---
title: Instalação no Kubernetes
description: Instale o controller por um chart OCI e configure um workflow em um cluster com Argo.
weight: 20
---

Esta é a instalação Helm comum para Kind e qualquer cluster Kubernetes existente compatível. O Argo Workflows é necessário; instale-o na etapa 1 se estiver ausente. O chart do IaC Stack Controller instala o controller, sua configuração, o CRD da IaCStack e as permissões nos namespaces configurados. Os WorkflowTemplates, as imagens dos runners e as ServiceAccounts de execução são definidos à parte.

Os comandos usam a release alpha `v0.1.0-alpha.1` e seu chart OCI correspondente. As imagens da release são destinadas a Linux/amd64. Use Helm 3 ou superior, kubectl, curl e um shell compatível com Bash. Para um laboratório completo em um cluster descartável, siga [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}). Para builds locais, consulte a [suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}).

## Requisitos do cluster Kubernetes

A instalação independe de distribuição e se aplica conceitualmente a ambientes Kubernetes gerenciados ou autogerenciados. Não exige comandos Kind nem credenciais AWS para instalar o controller. Use contexto sandbox autorizado, versões Kubernetes/Argo compatíveis, nodes Linux/amd64 disponíveis, acesso ao registry e permissões para CRDs, RBAC e workloads. O exemplo também precisa acessar a fonte Git e o registry de providers IaC.

Use namespaces isolados e release separada se outro controller ou stack já controlar esses recursos. Para exemplos multi-step com PVC, providencie StorageClass apropriada. Para recursos cloud reais, configure identidade, backend e rede no workflow, não no controller. Veja [Exemplo de integração EKS]({{< relref "/docs/getting-started/eks" >}}).

## 1. Confira a instalação do Argo

Selecione o contexto Kubernetes correto. Confirme que o controller do Argo observa o namespace onde o workflow vai rodar. Nos valores do quickstart, esse namespace é `argo-workflows`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
```

Se faltar Argo, instale-o no cluster sandbox selecionado (não execute criação nem seleção de contexto Kind):

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
```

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
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
```

Para usar seu próprio workflow, declare cada alias em `workflows` com namespace, template, ServiceAccount e os [outputs do contrato]({{< relref "/docs/reference/execution-contract" >}}). Crie os namespaces de destino antes. O chart dá acesso ao namespace das stacks e a cada namespace de execução cadastrado. Ao cadastrar vários workflows, indique em `defaultWorkflow` o alias usado por stacks sem `spec.workflowRef.name`.

## 3. Rode o workflow direto

```bash
sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|" workflow.yaml > workflow-release.yaml
# Para Terraform, antes de aplicar:
# sed -i.bak "s|iacstack-runner-opentofu:$APP_VERSION|iacstack-runner-terraform:$APP_VERSION|;s|value: tofu|value: terraform|" workflow-release.yaml
kubectl apply -f workflow-release.yaml
kubectl apply -f stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

Quando a stack estiver pronta, encerre o watch e confira o recurso.

```bash
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

A saída deve ser `Hello from IaCStack`. Para Terraform, use a imagem `ghcr.io/iacstack/iacstack-runner-terraform:$APP_VERSION` e defina `IAC_ENGINE` como `terraform` no arquivo do workflow antes de aplicá-lo.

O exemplo aplica automaticamente no namespace de laboratório. Se criou um cluster Kind, retorne ao [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}) para limpeza. Num cluster existente, consulte o [guia de atualização e desinstalação]({{< relref "/docs/operations/helm-lifecycle" >}}) e remova somente recursos de sua propriedade.

Continue com os [exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}) no mesmo contexto sandbox autorizado; não exclua um cluster Kubernetes existente para limpar o lab.

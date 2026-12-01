---
title: Primeiros passos
description: Instale o Argo Workflows e o controller e reconcilie um ConfigMap no Kind.
weight: 10
---

Instale o Argo Workflows e o IaC Stack Controller em um cluster isolado. Você vai registrar um workflow no Argo, aplicar uma `IaCStack` e acompanhar o OpenTofu criar e atualizar um ConfigMap. O state fica no Kubernetes e o exemplo dispensa credenciais de nuvem.

No final, você verá três objetos: a `IaCStack` que declarou, o `Workflow` que o Argo executou e o `ConfigMap` que a pipeline gerencia. Ao mudar um input da stack, começa uma nova execução. Você pode conferir cada etapa conforme avança.

**Pré-requisitos.** Docker (ou outro provedor de containers compatível com Kind), Kind, kubectl, Helm 3 ou superior, curl e um shell compatível com Bash. Use um cluster Linux/amd64: as imagens da release inicial são destinadas a essa arquitetura. Este guia usa o chart OCI e a imagem versionada do runner no GHCR, sem clonar o código nem construir imagens localmente. Para um cluster existente, consulte a [instalação com Helm]({{< relref "/docs/getting-started/helm" >}}). Para builds de desenvolvimento, consulte a [suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}).

## Escolha seu ambiente

**Kind é opcional.** Este quickstart cria um cluster Kubernetes descartável com nodes em containers, para aprender sem credenciais cloud. Controller, CRD, Helm Chart e contrato de execução não dependem do Kind.

- Lab local novo: continue abaixo.
- Cluster Kubernetes existente: use [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}); não crie nem exclua um cluster Kind.
- Amazon EKS: siga a mesma instalação Helm e veja [Exemplo de integração EKS]({{< relref "/docs/getting-started/eks" >}}) para workload identity, storage e state AWS.

As imagens da release inicial exigem nodes Linux/amd64. Compatibilidade com todas as distribuições Kubernetes ainda não está certificada. Confira os pré-requisitos do Argo e controller no seu cluster.

## Ordem de instalação

O Argo Workflows e o IaC Stack Controller têm instalações separadas. Comece pelo Argo (ou use uma instalação que já esteja saudável), instale o controller, registre e aplique o WorkflowTemplate e crie a primeira stack. O Argo e o controller usam releases Helm próprias. Aplique o template do exemplo e a stack depois que o controller estiver pronto.

[Entenda o WorkflowTemplate e o alias]({{< relref "/docs/how-it-works/argo-workflows" >}})

## 1. Instale o Argo Workflows

Crie um cluster descartável, selecione o contexto e instale o Argo pelo chart Helm.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
```

A release Helm instala o controller e os CRDs do Argo. O Argo será responsável por criar os Pods da pipeline de exemplo. O controller do Argo e o IaC Stack Controller têm papéis separados no lab.

Se o seu cluster de desenvolvimento já tem Argo no namespace `argo-workflows`, confirme que o controller do Argo observa esse namespace e que os CRDs estão estabelecidos.

## 2. Selecione a release e baixe os manifests de exemplo

Use a mesma release para o chart do controller e a imagem do runner. A versão do chart não tem o prefixo `v`; a tag da imagem tem. O exemplo abaixo usa a release alpha `v0.1.0-alpha.1`.

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.1.0-alpha.1
APP_VERSION=v0.1.0-alpha.1

mkdir -p iacstack-quickstart
cd iacstack-quickstart
{{< quickstart-assets "controller-config.yaml,workflow.yaml,stack.yaml" >}}
```

O WorkflowTemplate de exemplo é um fixture do repositório; nas próximas etapas, a referência da imagem local é substituída pela imagem da release selecionada.

## 3. Instale o controller e configure o alias

Passe a [configuração do exemplo]({{< site-asset "examples/quickstart/controller-config.yaml" >}}) como valores do chart. Ela registra o alias `direct` para o `WorkflowTemplate` `iacstack-quickstart-direct`.

```bash
helm upgrade --install iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --create-namespace \
  --values controller-config.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
```

O controller observa stacks em `platform-system`. O template registrado roda em `argo-workflows` e usa o namespace `iacstack-quickstart` para o ConfigMap e seu state. O alias `direct` valida, planeja e aplica automaticamente nesse ambiente descartável.

## 4. Aplique o WorkflowTemplate

O [manifesto do workflow]({{< site-asset "examples/quickstart/workflow.yaml" >}}) cria o namespace de laboratório e uma ServiceAccount com permissões para o alvo, o state e os resultados de tarefas do Argo. O WorkflowTemplate define a pipeline usada quando uma stack seleciona `direct`. Use a imagem do runner da mesma release, em vez da tag de desenvolvimento local.

```bash
sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|" workflow.yaml > workflow-release.yaml
kubectl apply -f workflow-release.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct
```

Para usar Terraform, edite `workflow-release.yaml` antes de aplicá-lo: use `ghcr.io/iacstack/iacstack-runner-terraform:$APP_VERSION` (substitua pela tag efetiva) e defina `IAC_ENGINE` como `terraform`. O chart do controller não muda.

## 5. Aplique a stack e inspecione o resultado

O manifesto conecta a fonte do módulo, o alias do workflow e o input que queremos gerenciar.

```yaml
{{< quickstart-stack >}}
```

```bash
kubectl apply -f stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

O [manifesto da stack]({{< site-asset "examples/quickstart/stack.yaml" >}}) seleciona `direct` e aponta para um [módulo pequeno de OpenTofu]({{< site-asset "examples/quickstart/module/main.tf" >}}). O workflow resolve a branch Git para um commit da tentativa. Quando a execução terminar, encerre o watch e confira o workflow e o ConfigMap gerenciado.

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

O último comando deve mostrar `Hello from IaCStack`. O status da stack mostra o resultado e o nome do workflow. No Argo, você vê a saída de validate, plan e apply. O ConfigMap confirma o resultado no Kubernetes.

Se a stack ficar pendente, rode `kubectl -n platform-system describe iacstack hello-stack` e confira o registro do alias `direct` e do WorkflowTemplate. Se o Argo criou o workflow mas o runner não iniciou, inspecione o Pod e confira as referências das imagens versionadas, a arquitetura dos nodes e o acesso ao GHCR. [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) · [UI do Argo Workflows]({{< relref "/docs/operations/argo-ui" >}})

Siga para o [tutorial de aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}}) para mudar a mensagem e observar outra reconciliação.

Antes de limpar o laboratório, experimente [criar seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) neste cluster. O tutorial usa os arquivos e as variáveis de release que você já preparou.

## 6. Limpe o laboratório

Quando terminar, exclua o cluster descartável. Isso remove o ConfigMap e o state criados no cluster.

```bash
kind delete cluster --name iacstack-quickstart
```

[Arquitetura]({{< relref "/docs/architecture" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}}) · [Suíte de testes de desenvolvimento]({{< relref "/docs/operations/kind-test-suite" >}})

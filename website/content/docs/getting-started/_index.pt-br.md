---
title: Primeiros passos
description: Instale o Argo Workflows e o controller e reconcilie um ConfigMap no Kind.
weight: 10
---

Instale o Argo Workflows e o IaC Stack Controller em um cluster isolado. Você vai registrar um workflow no Argo, aplicar uma `IaCStack` e acompanhar o OpenTofu criar e atualizar um ConfigMap. O state fica no Kubernetes e o exemplo dispensa credenciais de nuvem.

No final, você verá três objetos: a `IaCStack` que declarou, o `Workflow` que o Argo executou e o `ConfigMap` que a pipeline gerencia. Ao mudar um input da stack, começa uma nova execução. Você pode conferir cada etapa conforme avança.

**Pré-requisitos.** Docker com Buildx, Kind, kubectl, Helm, Git e curl. Enquanto o chart de release está em preparação, o guia instala o controller com imagens construídas localmente e Kustomize.

## Ordem de instalação

O Argo Workflows e o IaC Stack Controller têm instalações separadas. Comece pelo Argo (ou use uma instalação que já esteja saudável), instale o controller, registre e aplique o WorkflowTemplate e crie a primeira stack. Na distribuição de release, serão duas releases Helm. Neste guia, o controller é instalado com Kustomize a partir do código porque seu chart ainda está em preparação. Em ambos os casos, o template e a stack são aplicados depois que o controller estiver pronto.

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

Se o seu cluster de desenvolvimento já tem Argo no namespace `argo-workflows`, confirme que o controller do Argo observa esse namespace e que os CRDs estão estabelecidos. Os comandos de carregamento de imagens abaixo são para Kind.

## 2. Construa e carregue as duas imagens

```bash
git clone https://github.com/iacstack/iac-stack-controller.git
cd iac-stack-controller
docker build -t iacstack-controller:local .
docker buildx build --load --target runner-opentofu -t iacstack-runner-opentofu:local .
kind load docker-image --name iacstack-quickstart \
  iacstack-controller:local iacstack-runner-opentofu:local
```

A imagem do controller observa recursos `IaCStack`. A do runner é usada pelo workflow do Argo e contém OpenTofu, Git, jq e a CLI `iacstack`.

Para rodar o mesmo exemplo com Terraform, construa e carregue o target `runner-terraform` como `iacstack-runner-terraform:local`. No arquivo `quickstart/workflow.yaml` baixado, use essa tag no campo `image` do script e defina `IAC_ENGINE` como `terraform` antes de aplicar o workflow.

## 3. Instale o controller e configure o alias

Confira o [workflow e as permissões]({{< site-asset "examples/quickstart/workflow.yaml" >}}), a [configuração do controller]({{< site-asset "examples/quickstart/controller-config.yaml" >}}) e o [overlay Kustomize]({{< site-asset "examples/quickstart/kustomization.yaml" >}}). O overlay configura o alias `direct` no controller. Esse alias aponta para o template `iacstack-quickstart-direct` no namespace do Argo.

```bash
mkdir -p quickstart
cd quickstart
{{< quickstart-assets "workflow.yaml,controller-config.yaml,kustomization.yaml,stack.yaml" >}}
cd ..
kubectl create namespace platform-system --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k quickstart
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl -n platform-system rollout status deployment/iacstack-controller --timeout=180s
```

O controller observa stacks em `platform-system`. O template registrado roda em `argo-workflows` e usa o namespace `iacstack-quickstart` para o ConfigMap e seu state. O alias `direct` valida, planeja e aplica automaticamente nesse ambiente descartável.

## 4. Aplique o WorkflowTemplate

O [manifesto do workflow]({{< site-asset "examples/quickstart/workflow.yaml" >}}) cria o namespace de laboratório e uma ServiceAccount com permissões para o alvo, o state e os resultados de tarefas do Argo. O WorkflowTemplate é a definição da pipeline que será usada quando uma stack selecionar `direct`.

```bash
kubectl apply -f quickstart/workflow.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct
```

## 5. Aplique a stack e inspecione o resultado

O manifesto conecta a fonte do módulo, o alias do workflow e o input que queremos gerenciar.

```yaml
{{< quickstart-stack >}}
```

```bash
kubectl apply -f quickstart/stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

O [manifesto da stack]({{< site-asset "examples/quickstart/stack.yaml" >}}) seleciona `direct` e aponta para um [módulo pequeno de OpenTofu]({{< site-asset "examples/quickstart/module/main.tf" >}}). O workflow resolve a branch Git para um commit da tentativa. Quando a execução terminar, encerre o watch e confira o workflow e o ConfigMap gerenciado.

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

O último comando deve mostrar `Hello from IaCStack`. O status da stack mostra o resultado e o nome do workflow. No Argo, você vê a saída de validate, plan e apply. O ConfigMap confirma o resultado no Kubernetes.

Se a stack ficar pendente, rode `kubectl -n platform-system describe iacstack hello-stack` e confira o registro do alias `direct` e do WorkflowTemplate. Se o Argo criou o workflow mas o runner não iniciou, inspecione o Pod e confira se as duas imagens locais foram carregadas no cluster Kind certo. [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) · [UI do Argo Workflows]({{< relref "/docs/operations/argo-ui" >}})

Siga para o [tutorial de aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}}) para mudar a mensagem e observar outra reconciliação.

## 6. Limpe o laboratório

Quando terminar, exclua o cluster descartável. Isso remove o ConfigMap e o state criados no cluster.

```bash
kind delete cluster --name iacstack-quickstart
```

[Arquitetura]({{< relref "/docs/architecture" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}}) · [Suíte de testes de desenvolvimento]({{< relref "/docs/operations/kind-test-suite" >}})

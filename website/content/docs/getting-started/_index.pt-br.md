---
title: Primeiros passos
description: Instale o Argo Workflows e o controller e reconcilie um ConfigMap no Kind.
weight: 10
---

Instale o Argo Workflows e o IaC Stack Controller em um cluster isolado. Você vai registrar um workflow no Argo, aplicar uma `IaCStack` e acompanhar o OpenTofu criar e atualizar um ConfigMap. O state fica no Kubernetes e o exemplo dispensa credenciais de nuvem.

**Pré-requisitos.** Docker com Buildx, Kind, kubectl, Helm, Git e curl. Enquanto o chart de release está em preparação, o guia instala o controller com imagens construídas localmente e Kustomize.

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

Se o seu cluster de desenvolvimento já tem Argo no namespace `argo-workflows`, confirme que o controller do Argo observa esse namespace e que os CRDs estão estabelecidos. Os comandos de carregamento de imagens abaixo são para Kind.

## 2. Construa e carregue as duas imagens

```bash
git clone --branch import-standalone-controller https://github.com/iacstack/iac-stack-controller.git
cd iac-stack-controller
docker build -t iacstack-controller:local .
docker buildx build --load --build-context iacstack-source=. \
  -f tests/e2e/fixtures/runner.Dockerfile \
  -t iacstack-runner:local tests/e2e/fixtures
kind load docker-image --name iacstack-quickstart \
  iacstack-controller:local iacstack-runner:local
```

A imagem do controller observa recursos `IaCStack`. A do runner é usada pelo workflow do Argo e contém o OpenTofu, Git e a CLI `iacstack`.

## 3. Registre o workflow e instale o controller

Confira o [workflow e as permissões]({{< site-asset "examples/quickstart/workflow.yaml" >}}), a [configuração do controller]({{< site-asset "examples/quickstart/controller-config.yaml" >}}) e o [overlay Kustomize]({{< site-asset "examples/quickstart/kustomization.yaml" >}}). O manifesto cria o namespace do exemplo e uma ServiceAccount com permissões limitadas ao laboratório e aos resultados de tarefas do Argo. O overlay registra o alias `direct`.

```bash
mkdir -p quickstart
cd quickstart
{{< quickstart-assets "workflow.yaml,controller-config.yaml,kustomization.yaml,stack.yaml" >}}
cd ..
kubectl create namespace platform-system --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f quickstart/workflow.yaml
kubectl apply -k quickstart
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl -n platform-system rollout status deployment/iacstack-controller --timeout=180s
```

O workflow `direct` valida, planeja e aplica automaticamente. Use essa configuração no laboratório descartável.

## 4. Aplique a stack e inspecione o resultado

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

O último comando deve mostrar `Hello from IaCStack`. Siga para o [tutorial de aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}}) para mudar a mensagem e observar outra reconciliação.

## 5. Limpe o laboratório

Quando terminar, exclua o cluster descartável. Isso remove o ConfigMap e o state criados no cluster.

```bash
kind delete cluster --name iacstack-quickstart
```

[Arquitetura]({{< relref "/docs/architecture" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}}) · [Suíte de testes de desenvolvimento]({{< relref "/docs/operations/kind-test-suite" >}})

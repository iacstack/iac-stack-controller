---
title: Instalação no Kubernetes
description: Configure a seleção de templates confiáveis por nome em um namespace fixo. Mantenha os aliases existentes.
weight: 20
---

**v0.8.5.** Para atualizar uma instalação, siga o [guia de migração]({{< relref "/docs/operations/helm-lifecycle" >}}).

Para a primeira aprovação manual, siga um guia completo. Esta página explica os valores do Helm usados nesses guias.

[Kind]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS]({{< relref "/docs/eks-labs/s3" >}})

## 1. Confira o namespace de execução

Este perfil é para os laboratórios com OpenTofu e Argo. Use um cluster de teste isolado com StorageClass padrão. Confira o contexto antes de instalar o Argo em `argo-workflows`.

```bash
kubectl config current-context
```

```bash
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm -n argo-workflows --create-namespace --wait
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
kubectl get pods -n argo-workflows
kubectl get storageclass
```

## 2. Defina um perfil para o namespace da stack

Estes [valores para Kubernetes](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml) permitem que stacks em `platform-system` selecionem pelo nome um WorkflowTemplate confiável em `argo-workflows`. O perfil fixa a identidade do runner. Não é preciso cadastrar alias nem instalar outro CRD.

```yaml
controller:
  stackNamespace: platform-system
  watchAllNamespaces: false
workflows: []
nativeWorkflows:
  - stackNamespace: platform-system
    namespace: argo-workflows
    serviceAccountName: iacstack-quickstart
```

A [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml) usa `iacstack-kind-review` em `spec.workflowRef.name`. O [perfil do EKS](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-native.yaml) usa outro runner para `iacstack-manual-aws-sg`. Mantenha cada exemplo em seu próprio laboratório.

## 3. Instale uma vez

Instale em um cluster novo. O chart instala o controller, o RBAC e sete CRDs. Aguarde `deployed`.

```bash
VERSION=v0.8.5
REF=v0.8.5
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## Exemplo opcional com OpenTofu {#hello-stack}

Somente para os tutoriais que usam `hello-stack`, registre o template e crie a stack.

```bash
kubectl create -f "$LAB/quickstart-manual.yaml"
kubectl create -f "$LAB/quickstart-stack.yaml"
```

Siga a [revisão manual]({{< relref "/docs/getting-started/manual-quickstart" >}}) para `hello-stack` em `platform-system`. Confira a criação da ServiceAccount `hello-stack` em `iacstack-quickstart` e aguarde `Verified` e `Confirmed`.

## RBAC e namespaces {#rbac-and-namespaces}

Reserve a escrita no namespace de execução a mantenedores confiáveis. O perfil fixa namespace e ServiceAccount. Para limitar nomes de templates, imagens, fontes e inputs, use políticas externas de admissão. O RBAC das stacks sozinho não impõe essas restrições. [Identidade e permissões do runner]({{< relref "/docs/operations/rbac-identity" >}}).

Argo é o padrão. Um perfil com `engine: tekton` seleciona uma Pipeline no namespace configurado. Tekton exige configuração explícita. Instale o motor escolhido separadamente. Use um perfil por namespace de stacks. O controller observa os objetos nativos. Adicionar um template compatível ali dispensa alterar o Helm. Alterar o perfil exige atualizar os valores.

## Preserve os aliases

A busca nativa é opcional. O chart mantém por padrão o alias estático `iacstack`, `namespaceMode: stack` e `controller.watchAllNamespaces: true`. Um alias estático em `workflows` tem precedência em caso de nomes iguais. Omitir `workflowRef` usa o padrão estático. Com apenas perfis nativos, informe o nome. Use o arquivo completo de valores no upgrade. O Helm substitui listas mesmo com `--reuse-values`.

Se um alias estático estiver indisponível, a tentativa para. Não há busca por um nome igual em outro perfil ou motor. Confira colisões antes de remover aliases. Publique definições em namespaces protegidos e reveja os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) antes de permitir auxiliares e referências externas.

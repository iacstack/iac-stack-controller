---
title: Instalação no Kubernetes
description: Configure a seleção de templates confiáveis por nome em um namespace fixo. Mantenha os aliases existentes.
weight: 20
---

**Prévia da v0.7.0.** Aguarde a homologação e a publicação antes de instalar este chart. Para atualizar a v0.6.0, siga o [guia de migração]({{< relref "/docs/operations/helm-lifecycle" >}}).

Para a primeira aprovação manual, siga um guia completo. Esta página explica os valores do Helm usados nesses guias.

[Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · [Kind do zero]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS em sandbox]({{< relref "/docs/eks-labs" >}})

## 1. Confira o namespace de execução

Use o mesmo terminal após a etapa 1 e a instalação do Argo na etapa 2 do [quickstart Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}). Exija o cluster isolado original, Pods do Argo prontos e uma StorageClass padrão.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
kubectl get pods -n argo-workflows
kubectl get storageclass
```

## 2. Defina um perfil para o namespace da stack

Estes [valores para Kubernetes e Kind](https://github.com/iacstack/iac-stack-controller/blob/344e9faa0f79b52106ef1fda661d081b6de57a84/website/static/examples/kind-lab/quickstart-values.yaml) permitem que stacks em `platform-system` selecionem pelo nome um WorkflowTemplate confiável em `argo-workflows`. O perfil fixa a identidade do runner. Não é preciso cadastrar alias nem instalar outro CRD.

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

A [stack](https://github.com/iacstack/iac-stack-controller/blob/344e9faa0f79b52106ef1fda661d081b6de57a84/website/static/examples/kind-lab/quickstart-stack.yaml) usa `iacstack-kind-review` em `spec.workflowRef.name`. O [perfil do EKS](https://github.com/iacstack/iac-stack-controller/blob/344e9faa0f79b52106ef1fda661d081b6de57a84/website/static/examples/eks-lab/quickstart-native.yaml) usa outro runner para `iacstack-manual-aws-sg`. Mantenha cada exemplo em seu próprio laboratório.

## 3. Instale uma vez

Pule este bloco se já instalou o controller no quickstart. Em um cluster novo o chart instala o controller, seu RBAC e sete CRDs. Aguarde `deployed`.

```bash
VERSION=v0.7.0
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/344e9faa0f79b52106ef1fda661d081b6de57a84/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Continue pela etapa 3 do [guia Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}). Ela instala o template, as permissões do runner e o armazenamento. Em seguida, solicite a stack, revise o plano e aprove a execução.

## RBAC e namespaces {#rbac-and-namespaces}

Reserve a escrita no namespace de execução a mantenedores confiáveis. O perfil fixa namespace e ServiceAccount. Para limitar nomes de templates, imagens, fontes e inputs, use políticas externas de admissão. O RBAC das stacks sozinho não impõe essas restrições. [Identidade e permissões do runner]({{< relref "/docs/operations/rbac-identity" >}}).

Argo é o padrão. Um perfil com `engine: tekton` seleciona uma Pipeline no namespace configurado. Tekton continua experimental. Instale o motor escolhido separadamente. Use um perfil por namespace de stacks. O controller observa os objetos nativos. Adicionar um template compatível ali dispensa alterar o Helm. Alterar o perfil exige atualizar os valores.

## Preserve os aliases

A busca nativa é opcional. O chart mantém por padrão o alias estático `iacstack`, `namespaceMode: stack` e `controller.watchAllNamespaces: true`. Um alias estático em `workflows` tem precedência em caso de nomes iguais. Omitir `workflowRef` usa o padrão estático. Com apenas perfis nativos, informe o nome. Use o arquivo completo de valores no upgrade. O Helm substitui listas mesmo com `--reuse-values`.

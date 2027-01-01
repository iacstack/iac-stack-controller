---
title: Instalação no Kubernetes com Helm
linkTitle: Instalação com Helm
description: Configure a seleção de templates confiáveis por nome em um namespace fixo. Mantenha os aliases existentes.
weight: 20
---

## Instalação nova na v0.9.1

**Vai testar Composition?** Siga o [Quickstart no Kind]({{< relref "/docs/getting-started/composition-kind" >}}) em vez de executar o bloco abaixo. O laboratório instala o CRD opcional e configura o catálogo. Se o Controller já está instalado, veja [como atualizar]({{< relref "/docs/operations/helm-lifecycle#upgrade-091" >}}).

Para instalar apenas o Controller com a configuração padrão, use um cluster de teste com **Argo Workflows já instalado no namespace `argo`**. O chart cria os sete CRDs básicos e as permissões, inclusive no namespace do Argo. Confira o contexto e os pods do motor antes de continuar.

```bash
kubectl config current-context
kubectl get pods -n argo
```

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.9.1 -n iacstack-system --create-namespace --wait
kubectl get pods -n iacstack-system
```

Confira se os pods do Controller estão em `Running`, com os contêineres prontos. O chart não instala seu workflow nem cria uma Stack. Não repita a instalação com uma versão anterior.

## Referências de versões anteriores

[Controller v0.9.0 · Escolha quais extensões instalar]({{< relref "/docs/platform-090/installation" >}})

Para atualizar uma instalação, siga o [guia de migração]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Instalação padrão

O Helm instala o controller, seu RBAC e sete CRDs. Instale o motor escolhido separadamente. Se você já instalou pelo Quickstart, consulte os valores da release em vez de repetir a instalação.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.9.1 -n iacstack-system --create-namespace --wait
```

```bash
helm get values iacstack-controller -n iacstack-system --all
kubectl get pods -n iacstack-system
```

### Por que o Quickstart usa `-f`?

Os [valores publicados](https://github.com/iacstack/iac-stack-controller/blob/v0.9.1/charts/iacstack-controller/values.yaml) assumem o alias Argo `iacstack`, um template de mesmo nome e a ServiceAccount `iacstack-executor` no namespace da stack. O chart não cria a automação de exemplo.

| Definição | Comportamento na 0.9.1 |
| --- | --- |
| `-n iacstack-system` | Namespace da release. `controller.stackNamespace` vazio assume esse namespace e ancora a eleição de líder. |
| `controller.watchAllNamespaces: true` | Observa stacks em todos os namespaces. As permissões da identidade do runner continuam separadas. |
| `replicaCount: 2`, `controller.workers: 4`, `controller.leaderElection: true` | Duas réplicas com eleição de líder e quatro workers configurados. |
| `workflows` | Lista de aliases. Um único alias é o padrão implícito. Para vários aliases, defina `defaultWorkflow`. |
| `nativeWorkflows: []` | Busca nativa desativada. Cada perfil nativo exige um `stackNamespace` exato. |

Nos Quickstarts, o arquivo `-f` registra `terraform-manual` ou `ansible-manual` com aprovação gerenciada, digest e `ControllerClaimV1`. O Argo usa `templateRef` em `argo`. O Tekton usa `pipelineRef` com digest da especificação admitida em `tekton`. O manifesto `workflow.yaml` é instalado separadamente. Use `-n` no comando da stack para escolher seu namespace.

[Kind]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})

## Perfil nativo opcional com OpenTofu {#hello-stack}

Este é um laboratório independente para os tutoriais de `hello-stack`. Comece em **outro cluster vazio**. Este perfil limita a observação a `platform-system` e a execução a `argo-workflows`. Execute os três passos antes de criar a stack.

### 1. Confira o namespace de execução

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

### 2. Defina um perfil para o namespace da stack

Estes [valores para Kubernetes](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/kind-lab/quickstart-values.yaml) permitem que stacks em `platform-system` selecionem pelo nome um WorkflowTemplate confiável em `argo-workflows`. O perfil fixa a identidade do runner. Não é preciso cadastrar alias nem instalar outro CRD.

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

A [stack](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/v0.9.1/kind-lab/quickstart-stack.yaml) usa `iacstack-kind-review` em `spec.workflowRef.name`. O [perfil do EKS](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-native.yaml) usa outro runner para `iacstack-manual-aws-sg`. Mantenha cada exemplo em seu próprio laboratório.

### 3. Instale uma vez

Instale em um cluster novo. O chart instala o controller, o RBAC e sete CRDs. Aguarde `deployed`.

```bash
VERSION=v0.9.1
REF=a72facdeab71adc8aebec89c1448101f6efdea6c
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```


Somente para os tutoriais que usam `hello-stack`, registre o template e crie a stack.

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/kind-lab/quickstart-manual.yaml
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/kind-lab/quickstart-stack.yaml
```

Siga a [revisão manual]({{< relref "/docs/getting-started/manual-quickstart" >}}) para `hello-stack` em `platform-system`. Confira a criação da ServiceAccount `hello-stack` em `iacstack-quickstart` e aguarde `Verified` e `Confirmed`.

## RBAC e namespaces {#rbac-and-namespaces}

Reserve a escrita no namespace de execução a mantenedores confiáveis. O perfil fixa namespace e ServiceAccount. Para limitar nomes de templates, imagens, fontes e inputs, use políticas externas de admissão. O RBAC das stacks sozinho não impõe essas restrições. [Identidade e permissões do runner]({{< relref "/docs/operations/rbac-identity" >}}).

Argo é o padrão. Um perfil com `engine: tekton` seleciona uma Pipeline no namespace configurado. Tekton exige configuração explícita. Instale o motor escolhido separadamente. Use um perfil por namespace de stacks. O controller observa os objetos nativos. Adicionar um template compatível ali dispensa alterar o Helm. Alterar o perfil exige atualizar os valores.

## Preserve os aliases

A busca nativa é opcional. O chart mantém por padrão o alias estático `iacstack`, `namespaceMode: stack` e `controller.watchAllNamespaces: true`. Um alias estático em `workflows` tem precedência em caso de nomes iguais. Omitir `workflowRef` usa o padrão estático. Com apenas perfis nativos, informe o nome. Use o arquivo completo de valores no upgrade. O Helm substitui listas mesmo com `--reuse-values`.

Se um alias estático estiver indisponível, a tentativa para. Não há busca por um nome igual em outro perfil ou motor. Confira colisões antes de remover aliases. Publique definições em namespaces protegidos e reveja os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) antes de permitir auxiliares e referências externas.

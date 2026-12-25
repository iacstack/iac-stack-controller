---
title: Quickstart com Kind
description: Experimente a release publicada em um cluster Kubernetes local descartável.
weight: 10
---

**Trilha recomendada:** [Quickstart com aprovação manual]({{< relref "/docs/getting-started/manual-quickstart" >}}). Esta página mantém o procedimento existente; não substitua o gate ou as versões sem homologação.


**Exemplo publicado com Argo**. Os comandos usam o chart v0.6.0 e o runner correspondente. Para atualizar da v0.5.0, siga o [guia de instalação e migração]({{< relref "/docs/operations/helm-lifecycle" >}}). A escolha entre Terraform e OpenTofu define a ferramenta de IaC. O alias registrado define o motor de orquestração.

**Local · Sem AWS · Reserve 10–15 min com os pré-requisitos instalados.**

Crie sua primeira `IaCStack` em Kind: o Argo roda o workflow e cria um ConfigMap. Não precisa de AWS nem de build local.

**Pré-requisitos:** Docker ou outro runtime Kind, Kind, kubectl, Helm 3+, curl e Bash. Use nós Linux/amd64.

## 1. Prepare o cluster e instale

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
```

```bash
{{< quickstart-command "argo" >}}
```

Instale o controller com o alias de exemplo:

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.6.0
APP_VERSION=v0.6.0
{{< quickstart-command "install" >}}
```

## 2. Crie e verifique o ConfigMap

O chart instala o controller; o bloco abaixo instala o workflow e envia a intenção em `stack.yaml`.

```bash
{{< quickstart-command "render" >}}
{{< quickstart-command "runner" >}}
{{< quickstart-command "apply-workflow" >}}
{{< quickstart-command "apply-stack" >}}
{{< quickstart-command "first" >}}
```

O Workflow deve terminar em `Succeeded` e o ConfigMap mostrar `Hello from IaCStack`. O exemplo usa OpenTofu. Para usar Terraform, substitua somente o `sed` do bloco anterior por:

```bash
{{< quickstart-command "terraform" >}}
```

## 3. Continue ou limpe o ambiente

**Próximo passo: [Configure aprovação gerenciada pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md).** É um guia avançado para um workflow próprio com revisão de plano; não é a pausa nativa do Argo usada nos [laboratórios Kind]({{< relref "/docs/kind-labs" >}}).

Opcional: consulte o [diagnóstico com o plugin]({{< relref "/docs/operations/troubleshooting#stack-status" >}}). O primeiro resultado acima usa apenas `kubectl`, sem plugin.

Se terminou, exclua somente o cluster descartável deste guia:

```bash
kind delete cluster --name iacstack-quickstart
```

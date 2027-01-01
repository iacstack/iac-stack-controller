---
title: Aplicação direta com Kind
description: Crie um ConfigMap sem aprovação para os exercícios anteriores de Kind.
weight: 11
---

Use um cluster separado para os exercícios de OPA, aprovação nativa e drift. Para começar com aprovação gerenciada, siga o [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}).

**Exemplo com Argo**. Os comandos usam o chart v0.9.1 e o runner correspondente. Para atualizar uma instalação, siga o [guia de instalação e migração]({{< relref "/docs/operations/helm-lifecycle" >}}). A escolha entre Terraform e OpenTofu define a ferramenta de IaC. O alias registrado define o motor de orquestração.

**Local · Sem AWS · Reserve 10–15 min com os pré-requisitos instalados.**

Crie uma `IaCStack` no Kind. O Argo roda o workflow e cria um ConfigMap. Não precisa de AWS nem de build local.

**Pré-requisitos:** Docker ou outro runtime Kind, Kind, kubectl, Helm 3+, curl e Bash. Use nós Linux/amd64. O runner baixa e verifica o OpenTofu ou Terraform.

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
CHART_VERSION=0.9.1
APP_VERSION=v0.9.1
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

Opcional: consulte o [diagnóstico com o plugin]({{< relref "/docs/operations/troubleshooting#stack-status" >}}). O primeiro resultado acima usa apenas `kubectl`, sem plugin.

Se terminou, exclua somente o cluster descartável deste guia:

```bash
kind delete cluster --name iacstack-quickstart
```

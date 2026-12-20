---
title: Quickstart com Kind
description: Experimente a release publicada em um cluster Kubernetes local descartável.
weight: 10
---

Crie sua primeira `IaCStack` em Kind: o Argo roda o workflow e cria um ConfigMap. Não precisa de AWS nem de build local.

**Pré-requisitos:** Docker ou outro runtime Kind, Kind, kubectl, Helm 3+, curl e Bash. Use nós Linux/amd64.

## 1. Crie o cluster e instale o Argo

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
```

```bash
{{< quickstart-command "argo" >}}
```

## 2. Instale o IaC Stack

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.4.0
APP_VERSION=v0.4.0
{{< quickstart-command "install" >}}
```

## 3. Crie e confira o ConfigMap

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

## 4. Continue ou limpe o ambiente

Mantenha o cluster para [testar aprovação, OPA e drift]({{< relref "/docs/kind-labs" >}}) ou [criar seu workflow]({{< relref "/docs/tutorials/create-workflow" >}}). Algo não funcionou? Veja [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

Se terminou, exclua somente o cluster descartável deste guia:

```bash
kind delete cluster --name iacstack-quickstart
```

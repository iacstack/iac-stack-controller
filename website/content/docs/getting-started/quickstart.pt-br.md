---
title: Quickstart com Kind
description: Revise um plano do OpenTofu e aprove uma ServiceAccount local sem AWS.
weight: 10
---

**Prévia da v0.7.0.** Aguarde a homologação e publicação do plugin, chart e runner. Use dados de exemplo. Quem lê o Workflow pode ver o plano.

[Instale o plugin]({{< relref "/docs/getting-started/install-cli" >}}). Mantenha o Bash aberto. Você precisa de Docker em execução, Kind, Helm 3+ e internet. Pare se ocorrer um erro.

## 1. Crie o cluster

Execute `kind get clusters`. Pare se `iacstack-manual` já existir. Use um kubeconfig separado. Confira a StorageClass padrão.

```bash
set -e
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

## 2. Instale o Argo e o controller

O Argo executa as etapas. Aguarde `deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

O [arquivo de valores](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-values.yaml) registra o alias `manual-lab`. Aguarde `deployed` novamente.

```bash
VERSION=v0.7.0
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## 3. Solicite uma ServiceAccount

Registre o [workflow e as permissões](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-manual.yaml). A [stack](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-stack.yaml) fixa a revisão do [módulo OpenTofu](https://github.com/iacstack/iac-stack-controller/blob/8066f4d95788f123340573ea6a6625a5b0f03921/website/static/examples/kind-lab/pvc-module/main.tf). Aguarde `Pending`.

```bash
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Confira a execução em espera. O último comando deve ficar sem saída.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

## 4. Revise e aprove {#review}

Guarde os dois IDs antes de ler o plano. O plugin verifica o digest via Kubernetes.

```bash
WORKFLOW_UID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan hello-stack -n platform-system
```

Espere `1 to add, 0 to change, 0 to destroy`. Confira `hello-stack`, `Hello from Kind` e montagem automática de token desativada. Você também pode [rejeitar]({{< relref "/docs/getting-started/quickstart-review" >}}).

Confirme que os IDs continuam iguais. Aprove apenas esse plano em até uma hora. Se algum teste falhar, pare e refaça a revisão.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

## 5. Verifique e limpe {#verified}

Espere `Verified` e `Hello from Kind false`. [Diagnostique falhas ou consulte artefatos]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

### Exclua o laboratório {#cleanup}

Antes da exclusão, você pode testar [drift]({{< relref "/docs/tutorials/manual-drift" >}}) ou [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Exclua apenas este cluster descartável. O volume de estado será perdido. Confirme que saiu da lista.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

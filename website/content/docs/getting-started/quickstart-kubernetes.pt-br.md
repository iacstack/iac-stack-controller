---
title: Quickstart Argo · Kubernetes com PVC
description: Use OpenTofu e aprovação manual em um cluster de testes que você já tem.
weight: 9
---

**Primeiro resultado** Aprove um plano OpenTofu e leia `Hello from Kind` na nova ServiceAccount. A mensagem é a mesma no cluster existente.

## 1. Prepare a CLI e o cluster

Use uma pasta privada vazia no Bash em Linux/WSL amd64. Mantenha o terminal aberto e pare se algo falhar. Use kubectl, Helm 3+, curl, jq, unzip e sha256sum.

Use kubectl já conectado a um cluster de testes dedicado com nós Linux amd64 e StorageClass dinâmica padrão para dois volumes de 1 Gi. Reserve platform-system, argo-workflows e iacstack-quickstart para a instalação.

```bash
set -euo pipefail
umask 077
CTX=$(kubectl config current-context)
kubectl get storageclass
```

{{< quickstart-extra "Instale o plugin v0.8.5" >}}

Baixe os dois [arquivos da release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5) e confira o ZIP. Pare se o checksum divergir.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.5
for file in kubectl-iacstack-v0.8.5-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.5
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Extraia em uma pasta nova e confira a versão. Em outro terminal, exporte o mesmo PATH novamente.

```bash
BIN="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$BIN"
mkdir -p "$BIN"
unzip -q "$ASSET" -d "$BIN"
chmod +x "$BIN/kubectl-iacstack"
export PATH="$BIN:$PATH"
kubectl plugin list
kubectl iacstack version
test "$(kubectl iacstack version)" = "kubectl-iacstack $VERSION"
```

Confira se há um só plugin e se a versão é `kubectl-iacstack v0.8.5`. Resolva duplicações antes de continuar.

{{< /quickstart-extra >}}

## 2. Instale o Argo Workflows e o controller

Só para instalação nova. Reserve os nomes dos manifestos e restrinja a escrita. Nunca substitua objetos compartilhados.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
REF=v0.8.5
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## 3. Inspecione e registre o workflow

Confira runner, permissões de claim, PVC de estado e template `iacstack-kind-review`. O plano salvo tem volume próprio.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-manual.yaml"
```

## 4. Envie a intenção da stack

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
STACK_UID=$(kubectl create -f "$LAB/quickstart-stack.yaml" -o jsonpath='{.metadata.uid}')
kubectl iacstack status hello-stack -n platform-system
```

## 5. Revise o plano pendente {#review}

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
read -r WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack hello-stack -o json |
  jq -er --arg u "$STACK_UID" 'select(.metadata.uid==$u) | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID) | [.workflowUID,.approval.planID] | @tsv')
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
kubectl iacstack plan hello-stack -n platform-system
```

Espere apenas a criação de `hello-stack` em `iacstack-quickstart`, mensagem `Hello from Kind` e automount desativado. No destroy espere apenas sua remoção.

### Decide once {#decision}

Aprove só o que revisou. Para recusar, use `reject` e pare. Se o contexto ou os IDs mudarem, reinicie a revisão. A autorização técnica e o claim do runner continuam obrigatórios.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$STACK_UID:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o json |
  jq -e --arg w "$WORKFLOW_UID" '.status.execution | select(.workflowUID==$w and .reason=="Verified" and .closure=="Confirmed") | {result,reason,closure}'
```

Exija `Ready` na criação ou `Destroyed` na remoção, com `Verified / Confirmed`. Pare diante de qualquer outro resultado.

## 6. Verifique o recurso {#verified}

Confira `Hello from Kind false`. Mantenha os logs privados.

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
kubectl -n argo-workflows get pvc iacstack-kind-state
```

{{< quickstart-extra "Opcional · drift e solicitações" >}}

Antes da limpeza, experimente [drift]({{< relref "/docs/tutorials/manual-drift" >}}) ou [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}).

{{< /quickstart-extra >}}

## 7. Limpeza {#cleanup}

Retain preserva a conta se você apagar a stack primeiro. Solicite destroy e repita a [etapa 5](#review) com novos IDs.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl -n platform-system patch iacstack hello-stack --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Após Destroyed, exija a ausência do recurso. Preserve evidências e estado em caso de dúvida.

```bash
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.reason}')" = Destroyed:Verified
test -n "$STACK_UID"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
TARGET=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
test -z "$TARGET"
kubectl -n platform-system delete iacstack hello-stack
```

{{< quickstart-extra "Operador · apenas instalação dedicada" >}}

Confirme a propriedade e guarde os logs antes de liberar o PVC do lab. Preserve namespaces compartilhados, cluster e CRDs. Confira discos retidos.

```bash
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-kind-state --timeout=2m
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
```

{{< /quickstart-extra >}}

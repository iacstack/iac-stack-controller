---
title: Quickstart Argo · Kind com PVC
description: Escolha o Quickstart com Terraform e NGINX para testar drift ou use o exemplo de ServiceAccount com OpenTofu.
weight: 10
---

**Primeiro resultado:** uma ServiceAccount aprovada com `Hello from Kind`. [Comece aqui](#opentofu).

**[Opcional · Terraform e NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Publique uma página com duas réplicas, escale para cinco e aprove a correção do drift no IaC Stack. O guia inclui os dois planos e os logs dos dois applies.

## ServiceAccount com OpenTofu {#opentofu}

**v0.8.5 · Argo Workflows** Revise uma mudança do OpenTofu. A aprovação cria a ServiceAccount `hello-stack` em `iacstack-quickstart`. Confira a mensagem `Hello from Kind` na conta. Use dados de exemplo, pois quem lê o Workflow vê o plano.

## 1. Prepare o cluster

Inicie Docker e use Linux/WSL amd64 com Bash, kubectl, Helm 3+, curl, unzip e sha256sum. Use uma pasta nova. Pare se iacstack-manual existir ou algum comando falhar.

{{< quickstart-extra "Instale o Kind se necessário" >}}

```sh
set -e
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
set -e
kind get clusters
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
```


Se a CLI 0.8.5 já estiver instalada, defina `VERSION=v0.8.5` e pule o download.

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

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
test "$(kubectl config current-context)" = kind-iacstack-manual
```

## 2. Instale o Argo Workflows e o controller

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

```bash
REF=v0.8.5
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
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
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

{{< quickstart-extra "Conferir etapas e logs" >}}

```bash
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
```

{{< /quickstart-extra >}}


## 5. Revise e aprove o plano {#review}

Guarde o UID do workflow e o ID do plano atual. O plugin verifica o digest da revisão pelo Kubernetes. Você dispensa credenciais do Argo Server.

```bash
WORKFLOW_UID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan hello-stack -n platform-system
```

Para criar a conta, espere `1 to add, 0 to change, 0 to destroy`. Confira o nome `hello-stack`, namespace `iacstack-quickstart`, mensagem `Hello from Kind` e `automount_service_account_token = false`.

### Decida uma única vez {#decision}

Para recusar, pare aqui e use os [comandos de rejeição]({{< relref "/docs/getting-started/quickstart-review" >}}) no lugar do bloco abaixo.

**Aprove somente a mudança revisada**, em até uma hora. As verificações abaixo interrompem o fluxo se mudar o contexto, a execução ou o plano. Nesse caso, refaça a revisão.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

Espere a criação de uma `IaCStackApproval`. O controller ainda precisa autorizar a operação e o runner precisa confirmar o claim antes de aplicar o plano salvo.

## 6. Verifique o recurso {#verified}

Espere `Verified` e `Hello from Kind false`. Se os valores divergirem, confira o plano e as etapas. Mantenha os logs privados.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
test "$WORKFLOW_UID:Verified:Confirmed" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflowUID}:{.status.execution.reason}:{.status.execution.closure}')"
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Precisa de ajuda? [Confira a execução e as permissões]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

{{< quickstart-extra "Opcional · drift e solicitações" >}}

[Drift]({{< relref "/docs/tutorials/manual-drift" >}}) · [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}})

{{< /quickstart-extra >}}

## 7. Limpeza {#cleanup}

Remova apenas o Kind criado aqui. Isso também apaga o estado.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
```

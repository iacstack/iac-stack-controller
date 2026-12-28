---
title: Quickstart Argo · Kubernetes com PVC
description: Use OpenTofu e aprovação manual em um cluster de testes que você já tem.
weight: 9
---

**v0.8.6 · Argo Workflows** Revise uma mudança do OpenTofu. A aprovação cria a ServiceAccount `hello-stack` em `iacstack-quickstart`. Confira a mensagem `Hello from Kind` na conta. Use dados de exemplo, pois quem lê o Workflow vê o plano.

## 1. Prepare o terminal

Abra o Bash no Linux ou WSL x86-64 ou ARM64 em uma pasta vazia. Mantenha o mesmo terminal aberto e pare se ocorrer um erro. Tenha kubectl, Helm 3+, curl, unzip e sha256sum instalados. O laboratório dispensa Go, clone do repositório e CLI do Argo.

Use um cluster de testes isolado e descartável, com kubeconfig exclusivo. Você precisa de nós Linux AMD64 ou ARM64, permissões para instalar CRDs, RBAC e charts e acesso a GitHub, GHCR, imagens do Argo e provedores do OpenTofu. Volumes e nós podem gerar custos. Confira o provisionamento dinâmico na StorageClass padrão antes de começar. Para criar um Security Group real no EC2, use o [EKS · S3]({{< relref "/docs/eks-labs/s3" >}}).

```bash
set -eo pipefail
read -rp 'Lab kubeconfig path: ' KUBECONFIG
test -f "$KUBECONFIG"
export KUBECONFIG
kubectl config get-contexts
CTX=$(kubectl config current-context)
echo "$CTX"
kubectl get nodes
kubectl get storageclass
IN_USE=$(kubectl get namespace argo-workflows platform-system iacstack-quickstart --ignore-not-found -o name)
test -z "$IN_USE"
kubectl get crd -o name
```

Confirme o contexto esperado, nós Ready e uma StorageClass padrão para dois volumes de 1 Gi. Pare se já houver CRDs do Argo Workflows ou do IaC Stack ou qualquer um dos namespaces `argo-workflows`, `platform-system` e `iacstack-quickstart`. Se o ambiente for compartilhado, use [um novo laboratório Kind]({{< relref "/docs/getting-started/quickstart" >}}).

### Confira a CLI

Se `kubectl iacstack version` já mostra `kubectl-iacstack v0.8.6`, pule a instalação.

{{< quickstart-extra "Instale o plugin v0.8.6" >}}

Baixe os dois [arquivos da release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.6) e confira o ZIP. Pare se o checksum divergir.

No Linux ARM64, use `kubectl-iacstack-v0.8.6-linux-arm64.zip` no download e troque `linux-amd64` por `linux-arm64` em `ASSET`. Confira o checksum antes de instalar.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.6
for file in kubectl-iacstack-v0.8.6-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.6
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

Confira se há um só plugin e se a versão é `kubectl-iacstack v0.8.6`. Resolva duplicações antes de continuar.

{{< /quickstart-extra >}}

## 2. Instale o Argo Workflows e o controller

O Argo Workflows executa o workflow em `argo-workflows`. Aguarde o Helm indicar `deployed`.

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.6"
test "$(kubectl config current-context)" = "$CTX"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

Os [valores do controller](https://github.com/iacstack/iac-stack-controller/blob/v0.8.6/website/static/examples/kind-lab/quickstart-values.yaml) limitam as stacks a `platform-system` e permitem templates nativos em `argo-workflows` com a conta `iacstack-quickstart`. Restrinja a escrita de templates a administradores de confiança.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
REF=v0.8.6
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${REF#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Aguarde `deployed` antes de avançar.

## 3. Inspecione e registre o workflow

Confira o [workflow e as permissões](https://github.com/iacstack/iac-stack-controller/blob/v0.8.6/website/static/examples/kind-lab/quickstart-manual.yaml). O manifesto cria a conta do runner, permissões específicas para resultados, ServiceAccounts e claims de execução, o volume persistente `iacstack-kind-state` e o WorkflowTemplate `iacstack-kind-review`. O plano salvo usa outro volume temporário.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Espere o nome do template e `yes`.

## 4. Envie a intenção da stack

O campo `workflowRef.name` seleciona `iacstack-kind-review`. A [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.6/website/static/examples/kind-lab/quickstart-stack.yaml) fixa a revisão do módulo e define a mensagem da ServiceAccount.

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
kubectl iacstack status hello-stack -n platform-system
```

Confira se o plano está em `Pending` antes da revisão.

{{< quickstart-extra "Acompanhe as etapas e consulte os logs do plano" >}}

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

Para recusar, troque apenas `approve` por `reject` na última linha. A rejeição do destroy preserva o recurso e o estado. Mantenha a stack, os volumes e as permissões.

**Aprove somente a mudança revisada**, em até uma hora. As verificações abaixo interrompem o fluxo se mudar o contexto, a execução ou o plano. Nesse caso, refaça a revisão.

```bash
test "$(kubectl config current-context)" = "$CTX"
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
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
kubectl -n argo-workflows get pvc iacstack-kind-state
```

## 7. Drift opcional, destroy e limpeza {#cleanup}

O teste opcional de drift tem um roteiro separado no [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) e no [EKS/S3]({{< relref "/docs/eks-labs/s3" >}}). Não copie o contexto de outro ambiente para este cluster. Aqui, siga diretamente para a destruição governada.

Com `Retain`, excluir apenas a stack preserva o recurso. Solicite a destruição no mesmo cluster e com o mesmo estado.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system patch iacstack hello-stack --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Repita a [revisão e aprovação](#review) com os **novos** IDs. Espere `0 to add, 0 to change, 1 to destroy`. Aprove apenas a remoção de `hello-stack`. Volte aqui logo após a decisão.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.reason}{"\n"}'
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

Prossiga apenas após `Destroyed`, `Verified` e ausência da ServiceAccount. Se houver falha ou dúvida, mantenha a stack, o PVC e as permissões. Confirme que os namespaces continuam exclusivos deste laboratório.

Salve as evidências necessárias. Remover os workflows concluídos desta stack libera os pods e seus logs antes de excluir o PVC.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.reason}')" = Destroyed:Verified
TARGET=$(kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found -o name)
test -z "$TARGET"
STACK_UID=$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl -n platform-system delete iacstack hello-stack
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-kind-state --timeout=2m
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
```

Remova apenas os namespaces criados aqui. Preserve o cluster e os CRDs compartilhados. Verifique discos retidos com o responsável pelo armazenamento. A cobrança pode continuar até a liberação.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl delete namespace iacstack-quickstart platform-system argo-workflows
kubectl get namespace iacstack-quickstart platform-system argo-workflows --ignore-not-found
```

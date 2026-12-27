---
title: Quickstart Argo · Kubernetes com PVC
description: Use OpenTofu e aprovação manual em um cluster de testes que você já tem.
weight: 9
---

**v0.8.0** Use o plugin, o chart, o runner e os manifestos desta versão. Pare se faltar algum arquivo.

Você vai revisar um plano do OpenTofu e decidir se cria a ServiceAccount `hello-stack` no namespace `iacstack-quickstart`. Acompanhe tudo pelo kubectl. Quem lê o Workflow pode ver o plano. Use apenas dados de exemplo.

## 1. Prepare o terminal

Abra o Bash no Linux ou WSL x86-64 em uma pasta vazia. Mantenha o mesmo terminal aberto e pare se ocorrer um erro. Tenha kubectl, Helm 3+, unzip e sha256sum instalados. O laboratório dispensa Go, clone do repositório e CLI do Argo.

Use um cluster de testes isolado e descartável, com kubeconfig exclusivo. Você precisa de nós Linux AMD64, permissões para instalar CRDs, RBAC e charts e acesso a GitHub, GHCR, imagens do Argo e provedores do OpenTofu. Volumes e nós podem gerar custos. Confira o provisionamento dinâmico na StorageClass padrão antes de começar. Para criar um Security Group real no EC2, use o [EKS · S3]({{< relref "/docs/eks-labs/s3" >}}).

```bash
set -e
CTX=$(kubectl config current-context)
echo "$CTX"
kubectl get nodes
kubectl get storageclass
IN_USE=$(kubectl get namespace argo-workflows platform-system iacstack-quickstart --ignore-not-found -o name)
test -z "$IN_USE"
kubectl get crd -o name
```

Confirme o contexto esperado, nós Ready e uma StorageClass padrão para dois volumes de 1 Gi. Pare se já houver CRDs do Argo Workflows ou do IaC Stack ou qualquer um dos namespaces `argo-workflows`, `platform-system` e `iacstack-quickstart`. Se o ambiente for compartilhado, use [um novo laboratório Kind]({{< relref "/docs/getting-started/quickstart" >}}).

### Instale o plugin

Salve estes dois arquivos de [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) nesta pasta. Pare se algum estiver ausente.

- `kubectl-iacstack-v0.8.0-linux-amd64.zip`
- `kubectl-iacstack-SHA256SUMS`

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

As duas linhas devem coincidir com o digest da release. Extraia o executável e os avisos de licença em uma pasta nova e coloque-a no início do PATH.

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
kubectl iacstack --help
```

Confira se há apenas um `kubectl-iacstack` e se aparece `kubectl-iacstack v0.8.0`. Resolva duplicações antes de prosseguir.

## 2. Instale o Argo e o controller

O Argo executa o workflow em `argo-workflows`. Aguarde o Helm indicar `deployed`.

```bash
test "$(kubectl config current-context)" = "$CTX"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

Os [valores do controller](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-values.yaml) limitam as stacks a `platform-system` e permitem templates nativos em `argo-workflows` com a conta `iacstack-quickstart`. Restrinja a escrita de templates a administradores de confiança.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
REF=v0.8.0
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Aguarde `deployed` antes de avançar.

## 3. Inspecione e registre o workflow

**Gere seu próprio workflow:** o [guia de geração pela CLI]({{< relref "/docs/getting-started/generate" >}}) demonstra geração e validação offline do contrato para Argo e Tekton. Neste lab Argo real da 0.8.0, use o template da release e seu perfil correspondente, conforme abaixo. Um workflow gerado exige runner, kit, backend e perfil compatíveis; não o substitua no lab testado.

Confira o [workflow e as permissões](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-manual.yaml). O manifesto cria a conta do runner, permissões específicas para resultados, ServiceAccounts e claims de execução, o volume persistente `iacstack-kind-state` e o WorkflowTemplate `iacstack-kind-review`. O plano salvo usa outro volume temporário.

Se quiser visualizar o manifesto completo que você vai aplicar, abra o YAML abaixo.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl create -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Espere o nome do template e `yes`.

## 4. Envie a intenção da stack

Leia a [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-stack.yaml) completa abaixo. `workflowRef.name` seleciona diretamente o template. `sourceRef` fixa o [módulo OpenTofu](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/pvc-module/main.tf) em um commit que o runner confere. `inputs.message` define a anotação da ServiceAccount. Com `Retain`, apagar apenas a stack preserva o recurso.

Se quiser visualizar a intenção completa antes de enviá-la, abra o YAML abaixo.

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Aguarde `Pending`. Confira as etapas e os logs de planejamento. O último comando deve ficar sem saída porque a conta solicitada ainda não existe.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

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

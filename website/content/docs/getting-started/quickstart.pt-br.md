---
title: Quickstart Argo · Kind com PVC
description: Revise um plano do OpenTofu e aprove uma ServiceAccount local sem AWS.
weight: 10
---

**v0.8.0** Use o plugin, o chart, o runner e os manifestos desta versão. Pare se faltar algum arquivo.

Você vai revisar um plano do OpenTofu e decidir se cria a ServiceAccount `hello-stack` no namespace `iacstack-quickstart`. Acompanhe tudo pelo kubectl. Quem lê o Workflow pode ver o plano. Use apenas dados de exemplo.

## 1. Prepare o terminal

Abra o Bash no Linux ou WSL x86-64 em uma pasta vazia. Mantenha o mesmo terminal aberto e pare se ocorrer um erro. Tenha kubectl, Helm 3+, unzip e sha256sum instalados. O laboratório dispensa Go, clone do repositório e CLI do Argo.

Inicie o Docker e instale o Kind. Use containers Linux AMD64 com acesso a GitHub, GHCR, imagens do Argo e provedores do OpenTofu. Este laboratório dispensa conta AWS. Reserve um kubeconfig separado para manter os comandos fora do seu cluster habitual.

### Instale o Kind se ainda não estiver disponível

Confira que o Docker está em execução. Se o Kind já estiver instalado, confira a versão e prossiga. Para Linux/WSL amd64, o exemplo abaixo instala a versão 0.30.0; é uma preparação da máquina, antes do roteiro de homologação do cluster.

```sh
set -e
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

```bash
set -e
kind get clusters
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
```

Pare se `iacstack-manual` já existir ou se o arquivo kubeconfig já estiver em uso.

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

### Crie o cluster Kind

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

Confirme o contexto `kind-iacstack-manual` e uma StorageClass padrão para dois volumes de 1 Gi. Pare se o contexto for outro ou se faltar a classe.

## 2. Instale o Argo e o controller

O Argo executa o workflow em `argo-workflows`. Aguarde o Helm indicar `deployed`.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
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
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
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
kubectl iacstack list -n platform-system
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
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Precisa de ajuda? [Confira a execução e as permissões]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

## 7. Drift opcional e limpeza {#cleanup}

Para experimentar o destroy governado antes de remover o Kind, use somente os **dois primeiros blocos** do [procedimento de destruição do Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#cleanup), após definir `CTX=kind-iacstack-manual` e conferir o contexto. Entre esses blocos, volte à [revisão deste próprio lab](#review) e aprove o novo plano de destroy. Depois confirme `Destroyed`, `Verified` e a ausência da ServiceAccount. Não execute a remoção de namespaces ou Helm do outro guia. Apagar o cluster descartável sozinho não equivale a um destroy governado.

Antes da exclusão, você pode testar [drift]({{< relref "/docs/tutorials/manual-drift" >}}) ou [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Exclua apenas este cluster descartável. O volume de estado será perdido. Confirme que saiu da lista.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

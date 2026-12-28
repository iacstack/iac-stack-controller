---
title: Quickstart Argo · Kind com PVC
description: Escolha o Quickstart com Terraform e NGINX para testar drift ou use o exemplo de ServiceAccount com OpenTofu.
weight: 10
---

**[Comece com Terraform e NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Publique uma página com duas réplicas, escale para cinco e aprove a correção do drift no IaC Stack. O guia inclui os dois planos e os logs dos dois applies.

## ServiceAccount com OpenTofu {#opentofu}

**v0.8.5 · Argo Workflows** Revise uma mudança do OpenTofu. A aprovação cria a ServiceAccount `hello-stack` em `iacstack-quickstart`. Confira a mensagem `Hello from Kind` na conta. Use dados de exemplo, pois quem lê o Workflow vê o plano.

Abra o Bash no Linux ou WSL x86-64 em uma pasta vazia. Mantenha o mesmo terminal aberto e pare se ocorrer um erro. Tenha kubectl, Helm 3+, curl, unzip e sha256sum instalados. O laboratório dispensa Go, clone do repositório e CLI do Argo.

## 1. Instale o plugin kubectl iacstack {#plugin-download}

{{< plugin-install >}}

Inicie o Docker. Use containers Linux AMD64 com acesso a GitHub, GHCR, imagens do Argo e provedores do OpenTofu. Este laboratório dispensa conta AWS. Reserve um kubeconfig separado para manter os comandos fora do seu cluster habitual.

```bash
set -e
```

{{< quickstart-extra "Instale o Kind se necessário" >}}

```sh
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
kind get clusters
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
```

Pare se `iacstack-manual` já existir ou se o arquivo kubeconfig já estiver em uso.

### Crie o cluster Kind

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

Confirme o contexto `kind-iacstack-manual` e uma StorageClass padrão para dois volumes de 1 Gi. Pare se o contexto for outro ou se faltar a classe.

## 2. Instale o motor de workflows {#step-2}

{{< engine-tabs "2" "kind" >}}

O Argo Workflows executa o workflow em `argo-workflows`. Aguarde o Helm indicar `deployed`.

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
test "$(kubectl config current-context)" = kind-iacstack-manual
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

## 3. Instale o IaC Stack Controller {#step-3}

{{< engine-tabs "3" "kind" >}}

Os [valores do controller](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml) limitam as stacks a `platform-system` e permitem templates nativos em `argo-workflows` com a conta `iacstack-quickstart`. Restrinja a escrita de templates a administradores de confiança.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Aguarde `deployed` antes de avançar.

## 4. Registre o workflow {#step-4}

{{< engine-tabs "4" "kind" >}}

Confira o [workflow e as permissões](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-manual.yaml). O manifesto cria a conta do runner, permissões específicas para resultados, ServiceAccounts e claims de execução, o volume persistente `iacstack-kind-state` e o WorkflowTemplate `iacstack-kind-review`. O plano salvo usa outro volume temporário.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Espere o nome do template e `yes`.

## 5. Envie a intenção da stack {#step-5}

{{< engine-tabs "5" "kind" >}}

O campo `workflowRef.name` seleciona `iacstack-kind-review`. A [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml) fixa a revisão do módulo e define a mensagem da ServiceAccount.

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

## 6. Revise e aprove o plano {#review}

{{< engine-tabs "6" "kind" >}}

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

## 7. Verifique o recurso {#verified}

{{< engine-tabs "7" "kind" >}}

Espere `Verified` e `Hello from Kind false`. Se os valores divergirem, confira o plano e as etapas. Mantenha os logs privados.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Precisa de ajuda? [Confira a execução e as permissões]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

## 8. Drift opcional e limpeza {#cleanup}

{{< engine-tabs "8" "kind" >}}

Antes da exclusão, você pode testar [drift]({{< relref "/docs/tutorials/manual-drift" >}}) ou [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Exclua apenas este cluster descartável. O volume de estado será perdido. Confirme que saiu da lista.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

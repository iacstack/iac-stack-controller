---
title: Quickstart · Terraform e NGINX no Kind
description: Aprove o plano no Argo Workflows e corrija o drift de cinco réplicas para duas.
weight: 10
---

Com o IaC Stack v0.8.0, publique uma página no NGINX e corrija uma alteração manual. O Terraform cria um Deployment com duas réplicas, um Service e um ConfigMap. O Argo aguarda sua aprovação nos dois planos.

Para os tutoriais que usam `hello-stack`, siga o [laboratório de ServiceAccount com OpenTofu](#opentofu). Use um cluster descartável separado para cada laboratório.

## 1. Instale o plugin

Abra o Bash em uma pasta vazia no Linux x86-64 ou Git Bash no Windows x64. Use Docker local com contêineres Linux, Kind, kubectl, Helm 3, curl, unzip e sha256sum. Use somente dados de exemplo. Os leitores do Workflow podem ver o plano. Interrompa em caso de erro.

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
URL=https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION
case "$(uname -s)" in
  Linux) OS=linux ; EXT= ;;
  MINGW*|MSYS*) OS=windows ; EXT=.exe ;;
  *) exit 1 ;;
esac
ZIP=kubectl-iacstack-$VERSION-$OS-amd64.zip
curl -fsSL "$URL/$ZIP" -o "$ZIP"
curl -fsSL "$URL/kubectl-iacstack-SHA256SUMS" -o sums
grep -Fx "$(sha256sum "$ZIP")" sums
mkdir bin
unzip -q "$ZIP" -d bin
chmod +x "bin/kubectl-iacstack$EXT"
export PATH="$PWD/bin:$PATH"
kubectl iacstack version
```

## 2. Crie o cluster e instale os componentes

Confira se o nome está livre e se existe uma StorageClass padrão. Mantenha o mesmo terminal. Os exemplos são arquivos do site e usam as imagens publicadas da v0.8.0.

```bash
export KUBECONFIG=kind.yaml
CLUSTER=iacstack-nginx
kind get clusters
test ! -e "$KUBECONFIG"
if kind get clusters | grep -Fxq "$CLUSTER"; then exit 1; fi
kind create cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG" --wait 2m
test "$(kubectl config current-context)" = "kind-$CLUSTER"
kubectl get storageclass

LAB=https://iacstack.io/examples/terraform-nginx
for f in main.tf values.yaml workflow.yaml stack.yaml; do
  curl -fsSL "$LAB/$f" -o "$f"
done
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm --version 2.0.20 -n argo-workflows --create-namespace --wait
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.0 -n platform-system --create-namespace -f values.yaml --wait
```

## 3. Revise o módulo e registre o workflow

O gerador cria uma referência offline. O arquivo aplicado é o pacote específico do NGINX. Revise suas permissões, volumes e imagens. O ConfigMap imutável `nginx-module` contém a cópia de `main.tf` usada pelo runner. O template confere seu SHA-256 com a revisão da stack antes de planejar e aplicar. Editar só a cópia local não muda a execução.

```bash
kubectl iacstack generate workflow --tool terraform --engine argo --backend pvc --preset manual-approval --output exemplo
kubectl iacstack contract validate exemplo/workflow.yaml
cat main.tf
cat workflow.yaml
sed -n '/^apiVersion: argoproj.io/,$p' workflow.yaml > review.yaml
kubectl iacstack contract validate review.yaml
kubectl apply -f workflow.yaml
cat stack.yaml
kubectl create -f stack.yaml
kubectl iacstack list -n platform-system
kubectl iacstack status web-stack -n platform-system
```

## 4. Revise o plano e aprove pelo ID

Aguarde `APPROVAL Pending`. Capture a identidade da execução antes de revisar. O ID pertence a um único plano. No Git Bash grave apenas os caracteres do ID e uma quebra de linha LF.

```bash
current_plan() {
  kubectl get iacstack web-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}'
}
BINDING=$(current_plan)
PLAN_ID=${BINDING#*:}
test -n "${BINDING%:*}"
test -n "$PLAN_ID"
printf '%s\n' "$PLAN_ID" > plan.id
kubectl iacstack plan web-stack -n platform-system
```

Para a criação, espere três adições, nenhuma alteração e nenhuma exclusão. Confira o namespace, a imagem e as duas réplicas. Na segunda aprovação, aceite apenas a correção de réplicas descrita no passo 6. Se qualquer campo divergir, pare e revise o novo plano.

```bash
read -r PLAN_ID < plan.id && echo "$PLAN_ID"
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  test "$BINDING" = "$(current_plan)" &&
  test "$PLAN_ID" = "${BINDING#*:}" &&
  kubectl iacstack approve web-stack -n platform-system --plan-id "$PLAN_ID"
```

## 5. Acompanhe o apply e abra o NGINX

A aprovação libera o apply do plano salvo. Aguarde a etapa `apply` terminar antes de consultar os logs. Verifique `Succeeded`, `Verified` e duas réplicas disponíveis.

```bash
kubectl iacstack steps web-stack -n platform-system
kubectl iacstack logs web-stack -n platform-system --step apply
kubectl iacstack status web-stack -n platform-system
kubectl get deployments,pods,services -n iacstack-quickstart
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

Abra [a página local](http://127.0.0.1:18082). Confira “Managed by Terraform” e encerre o encaminhamento com Ctrl+C.

## 6. Provoque o drift e aprove a correção

O intervalo de dois minutos começa no fim da execução anterior. Aguarde uma nova execução com `TRIGGER DriftCheck` e `NoChanges`. Escale por fora do Terraform.

```bash
kubectl iacstack status web-stack -n platform-system
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
kubectl get deployments,pods,services -n iacstack-quickstart
```

Confira cinco pods. Na próxima execução `DriftCheck`, espere `Pending`. Repita **todo o passo 4**, capturando o novo ID. O plano deve atualizar apenas o Deployment de cinco para duas réplicas, sem criar nem excluir recursos. Após a aprovação, repita o passo 5. Confira uma alteração aplicada e duas réplicas disponíveis.

## 7. Remova o cluster de teste

A remoção apaga os volumes de estado do laboratório.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  kind delete cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG"
```

---

## Outro laboratório · ServiceAccount com OpenTofu {#opentofu}

**v0.8.0 · Argo Workflows** Revise uma mudança do OpenTofu. A aprovação cria a ServiceAccount `hello-stack` em `iacstack-quickstart`. Confira a mensagem `Hello from Kind` na conta. Use dados de exemplo, pois quem lê o Workflow vê o plano.

## 1. Prepare o terminal

Abra o Bash no Linux ou WSL x86-64 em uma pasta vazia. Mantenha o mesmo terminal aberto e pare se ocorrer um erro. Tenha kubectl, Helm 3+, curl, unzip e sha256sum instalados. O laboratório dispensa Go, clone do repositório e CLI do Argo.

Inicie o Docker. Use containers Linux AMD64 com acesso a GitHub, GHCR, imagens do Argo e provedores do OpenTofu. Este laboratório dispensa conta AWS. Reserve um kubeconfig separado para manter os comandos fora do seu cluster habitual.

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

Pare se `iacstack-manual` já existir ou se o arquivo kubeconfig já estiver em uso.

### Confira a CLI

Se o plugin v0.8.0 já estiver no PATH, execute `VERSION=v0.8.0` e pule a instalação abaixo.

{{< quickstart-extra "Instale o plugin v0.8.0" >}}

Baixe os dois [arquivos da release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) e confira o ZIP. Pare se o checksum divergir.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.0
for file in kubectl-iacstack-v0.8.0-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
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

Confira se há um só plugin e se a versão é `kubectl-iacstack v0.8.0`. Resolva duplicações antes de continuar.

{{< /quickstart-extra >}}

### Crie o cluster Kind

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

Confirme o contexto `kind-iacstack-manual` e uma StorageClass padrão para dois volumes de 1 Gi. Pare se o contexto for outro ou se faltar a classe.

## 2. Instale o Argo Workflows e o controller

O Argo Workflows executa o workflow em `argo-workflows`. Aguarde o Helm indicar `deployed`.

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.0"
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

Confira o [workflow e as permissões](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-manual.yaml). O manifesto cria a conta do runner, permissões específicas para resultados, ServiceAccounts e claims de execução, o volume persistente `iacstack-kind-state` e o WorkflowTemplate `iacstack-kind-review`. O plano salvo usa outro volume temporário.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Espere o nome do template e `yes`.

## 4. Envie a intenção da stack

O campo `workflowRef.name` seleciona `iacstack-kind-review`. A [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-stack.yaml) fixa a revisão do módulo e define a mensagem da ServiceAccount.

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

Antes da exclusão, você pode testar [drift]({{< relref "/docs/tutorials/manual-drift" >}}) ou [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Exclua apenas este cluster descartável. O volume de estado será perdido. Confirme que saiu da lista.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

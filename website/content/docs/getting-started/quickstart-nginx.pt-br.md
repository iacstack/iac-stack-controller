---
title: Quickstart · Terraform e NGINX no Kind
description: Aprove o plano no Argo Workflows e corrija o drift de cinco réplicas para duas.
weight: 11
---

Com o IaC Stack v0.8.6, publique uma página no NGINX e corrija uma alteração manual. O Terraform cria um Deployment com duas réplicas, um Service e um ConfigMap. O Argo aguarda sua aprovação nos dois planos.

Para os tutoriais que usam `hello-stack`, siga o [laboratório de ServiceAccount com OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}#opentofu). Use um cluster descartável separado para cada laboratório.

## 1. Instale o plugin

Abra o Bash em uma pasta vazia no Linux x86-64 ou Git Bash no Windows x64. Use Docker local com contêineres Linux, Kind, kubectl, Helm 3, curl, unzip e sha256sum. Use somente dados de exemplo. Os leitores do Workflow podem ver o plano. Interrompa em caso de erro.

Defina a versão e a origem do plugin. O Bash vai parar se um comando falhar.

```bash
set -eo pipefail
umask 077
VERSION=v0.8.6
URL=https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION
```

Selecione o pacote para Linux ou Git Bash no Windows.

```bash
case "$(uname -s)" in
  Linux) OS=linux ; EXT= ;;
  MINGW*|MSYS*) OS=windows ; EXT=.exe ;;
  *) exit 1 ;;
esac
```

Baixe o ZIP e a lista de checksums da mesma release.

```bash
case "$(uname -m)" in
  x86_64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) exit 1 ;;
esac
ZIP=kubectl-iacstack-$VERSION-$OS-$ARCH.zip
curl -fsSL "$URL/$ZIP" -o "$ZIP"
curl -fsSL "$URL/kubectl-iacstack-SHA256SUMS" -o sums
```

Confira a soma do ZIP. Só avance se o ZIP aparecer com `OK`.

```bash
sha256sum --check --ignore-missing sums
```

Extraia o plugin e adicione a pasta ao PATH desta sessão.

```bash
mkdir bin
unzip -q "$ZIP" -d bin
chmod +x "bin/kubectl-iacstack$EXT"
export PATH="$PWD/bin:$PATH"
```

Confira se o kubectl encontra a versão v0.8.6.

```bash
kubectl iacstack version
```

## 2. Crie o cluster e instale os componentes

Confira se o nome está livre e se existe uma StorageClass padrão. Mantenha o mesmo terminal. Os exemplos e as imagens usam a mesma versão v0.8.6.

Reserve um kubeconfig exclusivo e confira os nomes em uso.

```bash
export KUBECONFIG=kind.yaml
CLUSTER=iacstack-nginx
kind get clusters
```

Interrompa se o arquivo ou o cluster já existir.

```bash
test ! -e "$KUBECONFIG"
CLUSTERS=$(kind get clusters)
for name in $CLUSTERS; do
  if [[ "$name" == "$CLUSTER" ]]; then exit 1; fi
done
```

Crie o cluster Kind e aguarde o nó ficar pronto.

```bash
kind create cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG" --wait 2m
```

Confirme o contexto e procure a StorageClass marcada como padrão. Ela atende aos volumes de estado e de plano.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER"
kubectl get storageclass
```

### Arquivos do laboratório

Baixe o módulo Terraform, a página HTML, os valores do Helm, os recursos de apoio, o template e a stack. Mantenha os arquivos juntos e preserve as quebras de linha LF.

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$VERSION/website/static/examples/terraform-nginx
for f in main.tf index.html values.yaml resources.yaml workflow.yaml stack.yaml; do
  curl -fsSL "$LAB/$f" -o "$f"
done
```

### Instalação do Argo Workflows

O Helm cria o namespace `argo-workflows` e instala o executor das etapas do workflow. Aguarde `STATUS: deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait
```

### Instalação do IaC Stack Controller

O controller acompanha as stacks em `platform-system`. O arquivo `values.yaml` indica qual conta do Argo pode executar o template. Aguarde `STATUS: deployed`.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.6 \
  -n platform-system --create-namespace \
  -f values.yaml --wait
```

## 3. Revise o módulo e registre o workflow

Leia o módulo que será executado. Localize `replicas = 2` no Deployment, o Service e o ConfigMap que lê `index.html`.

```bash
cat main.tf
```

Confira a página que o NGINX vai servir.

```bash
cat index.html
```

### Gere um workflow de referência (opcional)

Gere um exemplo genérico para comparação. Na próxima seção, use o template do NGINX baixado no passo 2.

```bash
kubectl iacstack generate workflow --tool terraform --engine argo \
  --backend pvc --preset manual-approval --output exemplo
```

Valide o exemplo gerado localmente.

```bash
kubectl iacstack contract validate exemplo/workflow.yaml
```

### Registre o workflow do NGINX

Revise as permissões do runner, o namespace e a solicitação de volume persistente.

```bash
cat resources.yaml
```

Confira as etapas de plano, aprovação e apply do template.

```bash
cat workflow.yaml
```

Valide o mesmo template que será aplicado. Procure `StaticProfileValid`.

```bash
kubectl iacstack contract validate workflow.yaml
```

Crie os recursos de apoio para o runner e o estado do Terraform.

```bash
kubectl apply -f resources.yaml
```

Carregue os dois arquivos locais no ConfigMap do módulo no namespace do Argo.

```bash
kubectl create configmap nginx-module -n argo-workflows --from-file=main.tf --from-file=index.html
```

Torne a cópia imutável para preservar os arquivos entre o plano e o apply.

```bash
kubectl patch configmap nginx-module -n argo-workflows --type merge -p '{"immutable":true}'
```

Registre `nginx-review`. O template confere o digest dos dois arquivos antes de planejar e aplicar. Use os arquivos fornecidos sem alterações.

```bash
kubectl apply -f workflow.yaml
```

### Crie a stack

Confira `sourceRef`, `workflowRef` e `driftCheckInterval: 2m`. Omita `sourceRef.version`. O controller usa `latest` internamente. A fonte é um ConfigMap local, portanto nenhuma branch Git é baixada.

```bash
cat stack.yaml
```

Crie `web-stack` para iniciar o plano.

```bash
kubectl create -f stack.yaml
```

Liste as stacks no namespace do controller.

```bash
kubectl iacstack list -n platform-system
```

Repita até aparecer `APPROVAL Pending`.

```bash
kubectl iacstack status web-stack -n platform-system
```

## 4. Revise o plano e aprove pelo ID

Consulte juntos o UID do workflow e o ID do plano pendente para conferir os dois após a revisão.

```bash
current_plan() {
  kubectl get iacstack web-stack -n platform-system \
    -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}'
}
```

Guarde o par desta revisão.

```bash
BINDING=$(current_plan)
test -n "${BINDING%:*}"
```

Busque o ID do plano pendente diretamente no status da stack.

```bash
PLAN_ID=$(kubectl get iacstack web-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
```

Confira se o ID está preenchido antes de ler o plano.

```bash
test -n "$PLAN_ID"
echo "$PLAN_ID"
```

Revise as mudanças pela CLI.

```bash
kubectl iacstack plan web-stack -n platform-system
```

Na criação, confira a imagem do NGINX, duas réplicas e `3 to add, 0 to change, 0 to destroy`. Na correção, espere apenas a mudança de `5` para `2` e `0 to add, 1 to change, 0 to destroy`. Pare se algo divergir.

Aprove somente se o contexto, o workflow e o plano ainda forem os mesmos. Se alguma conferência falhar, recomece o passo 4.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  test "$BINDING" = "$(current_plan)" &&
  test "$PLAN_ID" = "${BINDING#*:}" &&
  kubectl iacstack approve web-stack -n platform-system --plan-id "$PLAN_ID"
```

## 5. Acompanhe o apply e abra o NGINX

A aprovação libera o apply do plano salvo. Aguarde a etapa `apply` terminar antes de consultar os logs. Verifique `Succeeded`, `Verified` e duas réplicas disponíveis.

Acompanhe as etapas até `apply` aparecer como `Succeeded`.

```bash
kubectl iacstack steps web-stack -n platform-system
```

Nos logs do Terraform, procure o resumo `Apply complete!`.

```bash
kubectl iacstack logs web-stack -n platform-system --step apply
```

Confirme o estado `ready` da stack e o motivo `Verified`.

```bash
kubectl iacstack status web-stack -n platform-system
```

Confira as duas réplicas e o Service `iacstack-demo`.

```bash
kubectl get deployments,pods,services -n iacstack-quickstart
```

### Acesso pelo navegador

Encaminhe a porta 80 do Service para a porta 18082 apenas na máquina local.

```bash
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

Abra [a página local](http://127.0.0.1:18082). Confira “Managed by Terraform” e encerre o encaminhamento com Ctrl+C.

## 6. Provoque o drift e aprove a correção

O intervalo de dois minutos começa no fim da execução anterior. Aguarde uma nova execução com `TRIGGER DriftCheck` e `NoChanges`. Escale por fora do Terraform.

Confira o gatilho e o resultado da verificação periódica.

```bash
kubectl iacstack status web-stack -n platform-system
```

Altere apenas o Deployment no Kubernetes. O módulo Terraform continua declarando duas réplicas.

```bash
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
```

Verifique quantas réplicas ficaram disponíveis.

```bash
kubectl get deployments,pods,services -n iacstack-quickstart
```

Confira cinco pods. Na próxima execução `DriftCheck`, espere `Pending`. Repita **todo o passo 4**, capturando o novo ID. O plano deve atualizar apenas o Deployment de cinco para duas réplicas, sem criar nem excluir recursos. Após a aprovação, repita o passo 5. Confira uma alteração aplicada e duas réplicas disponíveis.

## 7. Remova o cluster de teste

A remoção apaga os volumes de estado do laboratório.

Confira o contexto antes de remover o cluster Kind deste laboratório.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  kind delete cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG"
```

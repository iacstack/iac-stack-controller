---
title: Quickstart · Terraform e NGINX no Kind
description: Aprove o plano no Argo Workflows e corrija o drift de cinco réplicas para duas.
weight: 11
---

Com o IaC Stack v0.8.0, publique uma página no NGINX e corrija uma alteração manual. O Terraform cria um Deployment com duas réplicas, um Service e um ConfigMap. O Argo aguarda sua aprovação nos dois planos.

Para os tutoriais que usam `hello-stack`, siga o [laboratório de ServiceAccount com OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}#opentofu). Use um cluster descartável separado para cada laboratório.

## 1. Instale o plugin

Abra o Bash em uma pasta vazia no Linux x86-64 ou Git Bash no Windows x64. Use Docker local com contêineres Linux, Kind, kubectl, Helm 3, curl, unzip e sha256sum. Use somente dados de exemplo. Os leitores do Workflow podem ver o plano. Interrompa em caso de erro.

Defina a versão e a origem do plugin. O Bash vai parar se um comando falhar.

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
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
ZIP=kubectl-iacstack-$VERSION-$OS-amd64.zip
curl -fsSL "$URL/$ZIP" -o "$ZIP"
curl -fsSL "$URL/kubectl-iacstack-SHA256SUMS" -o sums
```

Confira a soma do ZIP. Só avance se aparecer a linha correspondente ao arquivo.

```bash
grep -Fx "$(sha256sum "$ZIP")" sums
```

Extraia o plugin e adicione a pasta ao PATH desta sessão.

```bash
mkdir bin
unzip -q "$ZIP" -d bin
chmod +x "bin/kubectl-iacstack$EXT"
export PATH="$PWD/bin:$PATH"
```

Confira se o kubectl encontra a versão v0.8.0.

```bash
kubectl iacstack version
```

## 2. Crie o cluster e instale os componentes

Confira se o nome está livre e se existe uma StorageClass padrão. Mantenha o mesmo terminal. Os exemplos são arquivos do site e usam as imagens publicadas da v0.8.0.

Reserve um kubeconfig exclusivo e confira os nomes em uso.

```bash
export KUBECONFIG=kind.yaml
CLUSTER=iacstack-nginx
kind get clusters
```

Interrompa se o arquivo ou o cluster já existir.

```bash
test ! -e "$KUBECONFIG"
if kind get clusters | grep -Fxq "$CLUSTER"; then exit 1; fi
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

Baixe o módulo Terraform, os valores do Helm, o workflow e a declaração da stack.

```bash
LAB=https://iacstack.io/examples/terraform-nginx
for f in main.tf values.yaml workflow.yaml stack.yaml; do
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
  --version 0.8.0 \
  -n platform-system --create-namespace \
  -f values.yaml --wait
```

## 3. Revise o módulo e registre o workflow

O gerador cria uma referência offline. O arquivo aplicado é o pacote específico do NGINX. Revise suas permissões, volumes e imagens. O ConfigMap imutável `nginx-module` contém a cópia de `main.tf` usada pelo runner. O template confere seu SHA-256 com a revisão da stack antes de planejar e aplicar. Editar só a cópia local não muda a execução.

Gere um exemplo local com Terraform, PVC e aprovação manual.

```bash
kubectl iacstack generate workflow --tool terraform --engine argo \
  --backend pvc --preset manual-approval --output exemplo
```

Valide o contrato do exemplo sem enviá-lo ao cluster.

```bash
kubectl iacstack contract validate exemplo/workflow.yaml
```

Localize `replicas = 2` no Deployment e identifique os outros dois recursos.

```bash
cat main.tf
```

Revise o pacote que será registrado, incluindo as permissões do runner.

```bash
cat workflow.yaml
```

Extraia apenas o WorkflowTemplate para a validação offline. Procure `StaticProfileValid`.

```bash
sed -n '/^apiVersion: argoproj.io/,$p' workflow.yaml > review.yaml
kubectl iacstack contract validate review.yaml
```

Registre o template `nginx-review` e os recursos de suporte no cluster.

```bash
kubectl apply -f workflow.yaml
```

### Criação da stack

Confira o módulo selecionado, o workflow e o intervalo `driftCheckInterval: 2m`.

```bash
cat stack.yaml
```

Crie `web-stack` para iniciar o primeiro plano.

```bash
kubectl create -f stack.yaml
```

Liste as stacks e consulte o estado de `web-stack`. Repita a consulta de status até aparecer `Pending`.

```bash
kubectl iacstack list -n platform-system
kubectl iacstack status web-stack -n platform-system
```

## 4. Revise o plano e aprove pelo ID

Aguarde `APPROVAL Pending`. Capture a identidade da execução antes de revisar. O ID pertence a um único plano. No Git Bash grave apenas os caracteres do ID e uma quebra de linha LF.

Defina uma função que consulta o UID do workflow e o ID do plano na mesma leitura.

```bash
current_plan() {
  kubectl get iacstack web-stack -n platform-system \
    -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}'
}
```

Guarde os identificadores da execução que você vai revisar.

```bash
BINDING=$(current_plan)
PLAN_ID=${BINDING#*:}
test -n "${BINDING%:*}"
test -n "$PLAN_ID"
```

Salve o ID em `plan.id` para exibi-lo antes da aprovação.

```bash
printf '%s\n' "$PLAN_ID" > plan.id
```

### Revisão do plano

Leia as mudanças propostas pelo Terraform.

```bash
kubectl iacstack plan web-stack -n platform-system
```

Para a criação, espere três adições, nenhuma alteração e nenhuma exclusão. Confira o namespace, a imagem e as duas réplicas. Na segunda aprovação, aceite apenas a correção de réplicas descrita no passo 6. Se qualquer campo divergir, pare e revise o novo plano.

Confira o ID que será passado à CLI.

```bash
read -r PLAN_ID < plan.id && echo "$PLAN_ID"
```

### Aprovação manual

O comando confere o contexto e os identificadores novamente. Se continuarem iguais, a CLI aprova o plano revisado.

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

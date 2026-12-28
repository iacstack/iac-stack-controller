---
title: Quickstart · Terraform e NGINX no Kind
description: Aprove o plano no Argo Workflows e corrija o drift de cinco réplicas para duas.
weight: 11
---

Com o IaC Stack v0.8.5, publique uma página no NGINX e corrija uma alteração manual. O Terraform cria um Deployment com duas réplicas, um Service e um ConfigMap. O Argo aguarda sua aprovação nos dois planos.

Para os tutoriais que usam `hello-stack`, siga o [laboratório de ServiceAccount com OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}#opentofu). Use um cluster descartável separado para cada laboratório.

Abra o Bash em uma pasta vazia no Linux x86-64 ou Git Bash no Windows x64. Use Docker local com contêineres Linux, Kind, kubectl, Helm 3, curl, unzip e sha256sum. Use somente dados de exemplo. Os leitores do Workflow podem ver o plano. Interrompa em caso de erro.

## 1. Instale o plugin kubectl iacstack {#plugin-download}

**Obrigatório** · [Instale o kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e confira a versão.

## 2. Crie o cluster Kind e instale o Argo Workflows {#step-2}

Confira se o nome está livre e se existe uma StorageClass padrão. Mantenha o mesmo terminal. Os exemplos e as imagens usam a mesma versão v0.8.5.

Comece com KUBECONFIG apontando para um arquivo novo. Pare se iacstack-nginx já existir.

```bash
set -eo pipefail
umask 077
: "${KUBECONFIG:?}"
kind get clusters
```

Interrompa se o arquivo ou o cluster já existir.

```bash
test ! -e "$KUBECONFIG"
```

Crie o cluster Kind e aguarde o nó ficar pronto.

```bash
kind create cluster --name iacstack-nginx --kubeconfig "$KUBECONFIG" --wait 2m
```

Confirme o contexto e procure a StorageClass marcada como padrão. Ela atende aos volumes de estado e de plano.

```bash
test "$(kubectl config current-context)" = kind-iacstack-nginx
kubectl get storageclass
```

### Arquivos do laboratório

Baixe o módulo Terraform, a página HTML, os valores do Helm, os recursos de apoio, o template e a stack. Mantenha os arquivos juntos e preserve as quebras de linha LF.

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/terraform-nginx/main.tf -o main.tf
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/terraform-nginx/index.html -o index.html
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/terraform-nginx/values.yaml -o values.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/terraform-nginx/resources.yaml -o resources.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/terraform-nginx/workflow.yaml -o workflow.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/terraform-nginx/stack.yaml -o stack.yaml
```

### Instalação do Argo Workflows

O Helm cria o namespace `argo-workflows` e instala o executor das etapas do workflow. Aguarde `STATUS: deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait
```

## 3. Instale o IaC Stack Controller {#step-3}

O controller acompanha as stacks em `platform-system`. O arquivo `values.yaml` indica qual conta do Argo pode executar o template. Aguarde `STATUS: deployed`.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 \
  -n platform-system --create-namespace \
  -f values.yaml --wait
kubectl get crd iacstacks.iacstack.io
```

## 4. Revise o módulo e registre o workflow {#step-4}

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

## 5. Revise o plano e aprove pelo ID {#step-5}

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

Aprove somente se o contexto, o workflow e o plano ainda forem os mesmos. Se alguma conferência falhar, recomece o passo 5.

```bash
test "$(kubectl config current-context)" = kind-iacstack-nginx &&
  test "$BINDING" = "$(current_plan)" &&
  test "$PLAN_ID" = "${BINDING#*:}" &&
  kubectl iacstack approve web-stack -n platform-system --plan-id "$PLAN_ID"
```

## 6. Acompanhe o apply e abra o NGINX {#step-6}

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

## 7. Provoque o drift e aprove a correção {#step-7}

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

Confira cinco pods. Na próxima execução `DriftCheck`, espere `Pending`. Repita **todo o passo 5**, capturando o novo ID. O plano deve atualizar apenas o Deployment de cinco para duas réplicas, sem criar nem excluir recursos. Após a aprovação, repita o passo 6. Confira uma alteração aplicada e duas réplicas disponíveis.

## 8. Remova o cluster de teste {#step-8}

A remoção apaga os volumes de estado do laboratório.

Confira o contexto antes de remover o cluster Kind deste laboratório.

```bash
test "$(kubectl config current-context)" = kind-iacstack-nginx &&
  kind delete cluster --name iacstack-nginx --kubeconfig "$KUBECONFIG"
```

---
title: Quickstart Kind
linkTitle: Kind
description: Publique o NGINX com Terraform e Argo Workflows, revise o plano e corrija o drift.
weight: 10
aliases:
  - /docs/getting-started/quickstart-nginx/
---

Você vai publicar uma página com duas réplicas, aumentar para cinco pelo Kubernetes e aprovar a volta para duas. Use um cluster Kind descartável. O runner pode ler stacks e criar claims em todos os namespaces. Quem lê o Workflow pode ver o plano. Use apenas módulos confiáveis e dados de teste.

## 1. Crie o cluster {#plugin-download}

[Instale o plugin v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) se necessário. Use Bash com Docker, Kind, kubectl e Helm 3+. Mantenha o mesmo terminal aberto e pare se um comando falhar.

```bash
kind create cluster --name iacstack-quickstart --wait 2m
kubectl config current-context
kubectl get storageclass
```

Confirme o contexto `kind-iacstack-quickstart` e uma StorageClass marcada como `(default)`.

## 2. Instale o Argo Workflows {#step-2}

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo-workflows --create-namespace --wait
```

## 3. Instale o IaC Stack Controller {#step-3}

O controller observa todos os namespaces. O alias `terraform-manual` usa um único WorkflowTemplate em `argo-workflows`. O comando também atualiza uma instalação anterior deste laboratório. Aguarde `STATUS: deployed`.

{{< lab-file "terraform-nginx/values.yaml" >}}

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f "$LAB/values.yaml"
```

## 4. Registre o workflow {#step-4}

- `resources.yaml` cria a ServiceAccount do runner, o RBAC, o namespace de destino e o PVC de estado. As permissões para alterar Deployments, Services e ConfigMaps ficam em `iacstack-quickstart`.
- `workflow.yaml` define o plano do Terraform, a aprovação manual e a aplicação do plano salvo.

{{< lab-file "terraform-nginx/resources.yaml" >}}
{{< lab-file "terraform-nginx/workflow.yaml" >}}

```bash
kubectl apply -f "$LAB/resources.yaml" -f "$LAB/workflow.yaml"
```

## 5. Publique o módulo e crie a stack {#step-5}

O ConfigMap imutável `nginx-module` contém `main.tf` e `index.html`. A stack `web-stack` seleciona esse módulo e agenda a verificação de drift a cada dois minutos.

{{< lab-file "terraform-nginx/module.yaml" >}}
{{< lab-file "terraform-nginx/stack.yaml" >}}

```bash
kubectl create -f "$LAB/module.yaml" -f "$LAB/stack.yaml"
```

## 6. Revise e aprove o plano {#review}

Guarde o UID da execução e o ID do plano que aparecem antes da revisão.

```bash
kubectl wait -n platform-system iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n platform-system
```

Na criação, confira `nginx:1.28-alpine`, duas réplicas e `3 to add, 0 to change, 0 to destroy`. O Terraform cria um Deployment, um Service e um ConfigMap em `iacstack-quickstart`.

Substitua `PLAN_ID` pelo ID revisado. Se o plano divergir, [rejeite ou investigue]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n platform-system --plan-id PLAN_ID
```

## 7. Confira o NGINX {#verified}

```bash
kubectl wait -n platform-system iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status web-stack -n platform-system
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Confira o mesmo UID, `Verified`, `InSync` e `2/2`. Abra [a página local](http://127.0.0.1:18082) enquanto o comando abaixo estiver ativo. Confira “Managed by Terraform” e encerre com Ctrl+C.

```bash
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

## 8. Provoque e corrija o drift {#drift}

Altere o Deployment diretamente. O Terraform continua declarando duas réplicas.

```bash
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
kubectl rollout status deployment/iacstack-demo -n iacstack-quickstart
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Confira `5/5`. [Repita o passo 6](#review) para aguardar o próximo `DriftCheck`. O intervalo começa no fim da execução anterior. Aprove com o **novo ID** somente se o plano reduzir as réplicas de cinco para duas com `0 to add, 1 to change, 0 to destroy`. [Repita a verificação](#verified) e confirme `2/2`.

### Teste outro módulo

Crie outro ConfigMap em `argo-workflows` com os arquivos do módulo em um único nível e backend local. Na cópia de `stack.yaml`, troque o nome da stack, o namespace e `sourceRef.repository` para `configmap://argo-workflows/NOME`. Use um nome simples em `sourceRef.path` e mantenha `terraform-manual`. Cada stack tem estado próprio. Use nomes de recursos distintos e ajuste o RBAC se o módulo precisar de outras permissões.

## 9. Remova o laboratório {#cleanup}

Este comando apaga o cluster de teste e todos os seus volumes de estado.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

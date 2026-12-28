---
title: Quickstart Kind
linkTitle: Kind
description: Revise e aprove um plano no Kubernetes. Publique o NGINX com Argo e Terraform ou crie uma ServiceAccount com Tekton e OpenTofu.
weight: 10
aliases:
  - /docs/getting-started/quickstart-kubernetes/
  - /docs/getting-started/quickstart-nginx/
---

Neste laboratório, você vai instalar o IaC Stack Controller, declarar o que quer criar em uma `IaCStack` e revisar o plano no terminal. Depois da sua aprovação, o workflow aplica o plano e você confere o resultado no Kubernetes.

Escolha um dos dois caminhos no passo 2.

- **Argo Workflows + Terraform** — publique o NGINX, abra a página e aumente o número de réplicas de duas para cinco. Depois, revise e aprove a correção do drift para voltar a duas.
- **Tekton Pipelines + OpenTofu** — crie uma ServiceAccount e confira a mensagem gravada nela. Para esse caminho, prepare antes o [kit Git e a imagem do runner]({{< relref "/docs/getting-started/adoption-kit" >}}).

## 1. Prepare o cluster {#plugin-download}

[Instale o plugin v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) se necessário. Use Bash com curl, kubectl e Helm 3+. Mantenha o mesmo terminal aberto e pare se um comando falhar.

**Já tem um cluster Kubernetes de teste?** Pule a criação do Kind e confira o contexto e a StorageClass abaixo. Use um cluster isolado com provisionamento dinâmico de volumes, acesso aos repositórios e permissão para instalar CRDs e RBAC. O exemplo Argo usa o namespace `argo`.

Para criar um cluster local, use Docker e a [versão estável mais recente do Kind](https://github.com/kubernetes-sigs/kind/releases/latest). Sem `--image`, o Kind usa a imagem padrão da versão instalada. Testamos com **Kind v0.33.0 e Kubernetes v1.37.0**. O Tekton deste guia exige Kubernetes 1.28 ou superior.

```bash
kind create cluster --name iacstack-quickstart --wait 2m
```

Nos dois casos, confira o cluster antes de instalar os componentes.

```bash
kubectl config current-context
kubectl get storageclass
```

Confirme o contexto do cluster de teste (`kind-iacstack-quickstart` no Kind) e uma StorageClass marcada como `(default)`.

## 2. Instale o motor de workflows {#step-2}

Selecione um motor para atualizar os próximos passos. Se já estiver instalado, confirme que ele atende aos namespaces do laboratório e vá ao passo 3.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

O runner do laboratório pode ler stacks e criar claims em todos os namespaces. Quem lê o Workflow pode ver o plano. Use apenas módulos confiáveis.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Use uma pasta vazia para os arquivos do laboratório. Confirme com a plataforma que o runner consegue baixar por HTTPS os dois commits do [kit e do módulo]({{< relref "/docs/getting-started/adoption-kit" >}}). No Kind, use a StorageClass `standard`.

O Tekton usa um `CustomRun` para aguardar sua decisão. Restrinja o acesso aos Secrets de revisão.

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
```

{{< engine-part "end" >}}

## 3. Instale o IaC Stack Controller {#step-3}

{{< engine-part "argo" >}}

O `-n iacstack-system` escolhe onde instalar o controller. Você pode usar outro namespace na instalação. Na v0.8.5, o `-f` configura o alias `terraform-manual` para usar o template e a conta `iacstack-runner` em `argo`. Esse alias atende stacks de qualquer namespace. Aguarde `STATUS: deployed`.

{{< lab-file "terraform-nginx/values.yaml" >}}

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

O Helm busca a configuração no repositório. Se o controller já acompanha `platform-system` com esse motor, pule a instalação.

Crie apenas os namespaces que ainda não existem.

```bash
kubectl create namespace iacstack-quickstart
kubectl create namespace tekton-pvc
```

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc-values.yaml
```

Confira se os três tipos de recurso foram registrados.

```bash
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackclaims.iacstack.io
```

{{< engine-part "end" >}}

## 4. Registre o workflow {#step-4}

{{< engine-part "argo" >}}

- `resources.yaml` cria a ServiceAccount do runner, o RBAC, o namespace de destino e o PVC de estado. As permissões para alterar Deployments, Services e ConfigMaps ficam em `iacstack-quickstart`.
- `workflow.yaml` define o plano do Terraform, a aprovação manual e a aplicação do plano salvo.

{{< lab-file "terraform-nginx/resources.yaml" >}}
{{< lab-file "terraform-nginx/workflow.yaml" >}}

```bash
kubectl apply \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/tekton-pvc-access.yaml" "access.yaml" "Ver conta, permissões e volumes" >}}

{{< lab-file "adoption/tekton-pvc.yaml" "workflow.yaml" "Ver a Pipeline do Tekton" >}}

```bash
curl -fsSL -o access.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc-access.yaml
curl -fsSL -o workflow.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc.yaml
```

Edite os dois arquivos. Substitua todas as ocorrências de cada marcador.

- Em `access.yaml`, substitua `STORAGE_CLASS` por `standard`. Se usar outra StorageClass POSIX, ajuste também `storageClass` em `workflow.yaml` e no escopo aprovado do kit.
- Em `workflow.yaml`, use `KIT_HTTPS_URL` para a URL do kit, `KIT_COMMIT` para o SHA completo aprovado e `RUNNER_IMAGE_DIGEST` para a imagem com digest.

Valide o contrato e teste o workflow localmente. Se os dois comandos passarem, crie os recursos de acesso.

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml
```

```bash
kubectl create -f access.yaml
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

## 5. Envie a intenção {#step-5}

{{< engine-part "argo" >}}

A intenção `web-stack` aponta para o [módulo Terraform no Git](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-nginx). A pasta contém `main.tf` e `index.html`. Sem `sourceRef.version`, o runner resolve a branch `main` no primeiro plano. Na prévia, o manifesto fixa um commit de homologação. O apply usa o mesmo código do plano aprovado. A stack verifica o drift a cada dois minutos.

{{< lab-file "terraform-nginx/stack.yaml" >}}

Crie a IaCStack `web-stack` no namespace `iacstack-quickstart`, criado no passo 4.

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/{{% quickstart-ref "kind-stack" %}}
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

A intenção escolhe o workflow em `workflowRef` e indica o código do OpenTofu em `sourceRef`. O resultado será a conta `hello-stack` no namespace `iacstack-quickstart`.

{{< lab-file "adoption/pvc-intent.yaml" "stack.yaml" "Ver a intenção" >}}

```bash
curl -fsSL -o stack.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/pvc-intent.yaml
```

Em `stack.yaml`, substitua `MODULE_COMMIT` pelo SHA aprovado do módulo `hello` no repositório cadastrado como `quickstart`. Esse commit é diferente do commit do kit.

```bash
kubectl create -f stack.yaml
```

{{< engine-part "end" >}}

## 6. Revise e aprove o plano {#review}

{{< engine-part "argo" >}}

Guarde o UID da execução e o ID do plano que aparecem antes da revisão.

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

Na criação, confira `nginx:1.28-alpine`, duas réplicas e `3 to add, 0 to change, 0 to destroy`. O Terraform cria um Deployment, um Service e o ConfigMap `iacstack-page` que fornece o HTML ao NGINX em `iacstack-quickstart`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Aguarde o pedido de aprovação. O primeiro comando mostra o UID da execução e o ID do plano. O segundo mostra as mudanças.

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan hello-stack -n platform-system
```

Para criar, espere `operation` igual a `apply` e apenas `create: 1` em `actions`. Confira os commits de `module` e `scripts`. A revisão resume as ações, então confira o destino e os valores em `stack.yaml`.

{{< engine-part "end" >}}

### Aprove o plano revisado {#decision}

{{< engine-part "argo" >}}

Substitua `PLAN_ID` pelo ID revisado. Se o plano divergir, [rejeite ou investigue]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Substitua `PLAN_ID` pelo ID que acabou de revisar. Aprove em até uma hora. Se algum comando falhar, a execução mudar ou o plano divergir, pare e refaça a revisão.

```bash
kubectl iacstack approve hello-stack -n platform-system --plan-id PLAN_ID
```

{{< engine-part "end" >}}

## 7. Confira o resultado {#verified}

{{< engine-part "argo" >}}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Confira o mesmo UID, `Verified`, `InSync` e `2/2`. Abra [a página local](http://127.0.0.1:18082) enquanto o comando abaixo estiver ativo. Confira “Managed by Terraform” e encerre com Ctrl+C.

```bash
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

**Provoque e corrija o drift**

Altere o Deployment diretamente. O Terraform continua declarando duas réplicas.

```bash
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
kubectl rollout status deployment/iacstack-demo -n iacstack-quickstart
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Confira `5/5`. [Repita o passo 6](#review) para aguardar o próximo `DriftCheck`. O intervalo começa no fim da execução anterior. Aprove com o **novo ID** somente se o plano reduzir as réplicas de cinco para duas com `0 to add, 1 to change, 0 to destroy`. [Repita a verificação](#verified) e confirme `2/2`.

Quer testar outro recurso no mesmo cluster? Crie uma nova intenção apontando para outro módulo Terraform.

{{< kind-example "Exemplo: crie um serviço com o HTTP Echo da HashiCorp" >}}

Compare esta intenção com a do passo 5. Dê à nova stack o nome `echo-stack` em `metadata.name` e aponte `spec.sourceRef.path` para `examples/terraform-http-echo`. Mantenha o workflow `terraform-manual` e as mesmas permissões.

O [módulo do laboratório](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-http-echo) cria um Deployment e um Service para o [HTTP Echo da HashiCorp](https://github.com/hashicorp/http-echo). Ele roda no Kind sem AWS e deixa o NGINX em execução. A intenção abaixo já traz as alterações.

{{< lab-file "terraform-http-echo/stack.yaml" "open" >}}

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-http-echo/{{% quickstart-ref "kind-stack" %}}
kubectl wait -n iacstack-quickstart iacstack/echo-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"PLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan echo-stack -n iacstack-quickstart
```

Aprove somente se o plano criar um Deployment e um Service chamados `iacstack-echo` e mostrar `2 to add, 0 to change, 0 to destroy`. Substitua `PLAN_ID` pelo ID que acabou de revisar para a `echo-stack`.

```bash
kubectl iacstack approve echo-stack -n iacstack-quickstart --plan-id PLAN_ID
```

Aguarde a confirmação e consulte o Service. A resposta esperada é `Hello from Kind`.

```bash
kubectl wait -n iacstack-quickstart iacstack/echo-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl get --raw /api/v1/namespaces/iacstack-quickstart/services/iacstack-echo:80/proxy/
```

{{< kind-example "end" >}}

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status hello-stack -n platform-system
```

Confirme `Verified` e `Confirmed` para o mesmo `WORKFLOW_UID`. Se o resultado for incerto, preserve o estado e não repita a aplicação.

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o yaml
```

Confira `metadata.annotations.message: Hello from Tekton` e `automountServiceAccountToken: false`.

{{< engine-part "end" >}}

## 8. Exclua o cluster criado com Kind {#cleanup}

**Se usou um cluster existente, pule este comando.** Os recursos e volumes do laboratório permanecem no cluster. Siga o procedimento de limpeza do seu ambiente.

Este comando apaga o cluster de teste e todos os seus volumes de estado.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

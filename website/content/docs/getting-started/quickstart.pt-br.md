---
title: Quickstart Kind · Terraform
linkTitle: Quickstart Kind · Terraform
description: Publique o NGINX com Terraform, aprove o plano e corrija o drift usando Argo Workflows ou Tekton Pipelines.
weight: 8
aliases:
  - /docs/getting-started/quickstart-kubernetes/
  - /docs/getting-started/quickstart-nginx/
---

Neste laboratório, você vai publicar o NGINX no Kubernetes com Terraform. No passo 2, escolha **Argo Workflows** ou **Tekton Pipelines**. Os dois motores usam a mesma `IaCStack` e o mesmo módulo.

Você vai revisar o plano no terminal, aprovar a criação de duas réplicas e abrir a página do NGINX. Depois, vai aumentar o número de réplicas para cinco e aprovar a correção do drift para voltar a duas.

Os runners são exemplos. Você pode [usar sua própria imagem e plugins]({{< relref "/docs/tutorials/custom-runner" >}}), preservando o contrato do perfil.

## 1. Prepare o cluster {#plugin-download}

[Instale o plugin v0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) se necessário. Use Bash com curl, kubectl e Helm 3+. Mantenha o mesmo terminal aberto e pare se um comando falhar.

**Já tem um cluster Kubernetes de teste?** Pule a criação do Kind e confira o contexto e a StorageClass abaixo. Use um cluster isolado com provisionamento dinâmico de volumes, acesso aos repositórios e permissão para instalar CRDs e RBAC. Reserve o namespace `argo` ou `tekton` para a execução.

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

Selecione um motor para atualizar os próximos passos. Se o motor já estiver instalado, confirme a versão e crie o namespace de execução apenas se faltar.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

O runner pode ler stacks e criar claims em todos os namespaces. Quem tem acesso de leitura ao Workflow do Argo pode ver o texto do plano. Use apenas módulos confiáveis e dados de exemplo.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

O runner pode ler stacks e criar claims em todos os namespaces. Use o Tekton v1.20.0 deste guia. O controller confere o hash da Pipeline registrada. Neste laboratório, o workflow salva o texto do plano em um Secret imutável no namespace `tekton`. Quem pode ler esse Secret também pode ver o plano. Use apenas módulos confiáveis e dados de exemplo.

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
kubectl create namespace tekton
```

{{< engine-part "end" >}}

## 3. Instale o IaC Stack Controller {#step-3}

Use um cluster de teste sem CRDs antigas. O Helm não atualiza CRDs existentes. O runner precisa baixar e verificar o Terraform 1.17.3.

{{< engine-part "argo" >}}

O `-n iacstack-system` escolhe onde instalar o controller. Você pode usar outro namespace na instalação. Na v0.9.2, o `-f` configura o alias `terraform-manual` para usar o template e a conta `iacstack-runner` em `argo`. Esse alias atende stacks de qualquer namespace. Aguarde `STATUS: deployed`.

{{< lab-file "v0.9.2/terraform-nginx/values.yaml" >}}

```bash
VERSION=v0.9.2
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

O `-n iacstack-system` escolhe onde instalar o controller. Você pode usar outro namespace na instalação. Na v0.9.2, o `-f` configura o alias `terraform-manual` para usar a Pipeline e a conta `iacstack-runner` em `tekton`. Esse alias atende stacks de qualquer namespace. Aguarde `STATUS: deployed`.

{{< lab-file "v0.9.2/terraform-nginx/tekton/values.yaml" >}}

```bash
VERSION=v0.9.2
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/tekton/values.yaml
```

{{< engine-part "end" >}}

## 4. Registre o workflow {#step-4}

O runner baixa os [scripts compartilhados](https://github.com/iacstack/iac-stack-controller/tree/89e074cbd56dc54305954f6fcf54a60e645a43a9/scripts) uma vez por execução, em um commit fixo. Validação, plano, autorização e aplicação usam o mesmo volume. O módulo da intenção fica em outra pasta. O checkout inclui `opa.sh` para etapas opcionais com OPA.

{{< engine-part "argo" >}}

- `resources.yaml` cria a ServiceAccount do runner, o RBAC, o namespace de destino e o PVC de estado. As permissões para alterar Deployments, Services e ConfigMaps ficam em `iacstack-quickstart`.
- `workflow.yaml` define o plano do Terraform, a aprovação manual e a aplicação do plano salvo.

{{< lab-file "terraform-nginx/resources.yaml" >}}
{{< lab-file "v0.9.2/terraform-nginx/workflow.yaml" >}}

```bash
kubectl apply \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

- `resources.yaml` cria a ServiceAccount do runner, o RBAC, o namespace de destino e o PVC de estado. As permissões para alterar Deployments, Services e ConfigMaps ficam em `iacstack-quickstart`.
- `workflow.yaml` define a Pipeline com o plano do Terraform, a aprovação manual e a aplicação do plano salvo.

{{< lab-file "terraform-nginx/tekton/resources.yaml" >}}
{{< lab-file "v0.9.2/terraform-nginx/tekton/workflow.yaml" >}}

```bash
kubectl apply \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/tekton/workflow.yaml
```

{{< engine-part "end" >}}

## 5. Envie a intenção {#step-5}

A intenção `web-stack` usa `iacstack.io/v1beta1` e aponta para o [módulo Terraform no Git](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-nginx). A pasta contém `main.tf` e `index.html`. `sourceRef.version` fixa o commit do módulo. O apply usa o mesmo código do plano aprovado. A stack verifica o drift a cada dois minutos.

{{< lab-file "beta/terraform-nginx/stack.yaml" >}}

Crie a IaCStack `web-stack` no namespace `iacstack-quickstart`, criado no passo 4.

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/beta/terraform-nginx/stack.yaml
```

## 6. Revise e aprove o plano {#review}

Guarde o UID da execução e o ID do plano que aparecem antes da revisão.

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

Na criação, confira `nginx:1.28-alpine`, duas réplicas e `3 to add, 0 to change, 0 to destroy`. O Terraform cria um Deployment, um Service e o ConfigMap `iacstack-page` que fornece o HTML ao NGINX em `iacstack-quickstart`.

### Aprove o plano revisado {#decision}

Substitua `PLAN_ID` pelo ID revisado. Se o plano divergir, [rejeite ou investigue]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

## 7. Confira o resultado {#verified}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

A tabela mostra `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

Confira o mesmo UID, `Verified`, `In sync` e `2/2`. Abra [a página local](http://127.0.0.1:18082) enquanto o comando abaixo estiver ativo. Confira “Managed by Terraform” e encerre com Ctrl+C.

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

{{< lab-example "Exemplo: crie um serviço com o HTTP Echo da HashiCorp" >}}

Compare esta intenção com a do passo 5. Dê à nova stack o nome `echo-stack` em `metadata.name` e aponte `spec.sourceRef.path` para `examples/terraform-http-echo`. Mantenha o workflow `terraform-manual` e as mesmas permissões.

O [módulo do laboratório](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-http-echo) cria um Deployment e um Service para o [HTTP Echo da HashiCorp](https://github.com/hashicorp/http-echo). Ele roda no Kind sem AWS e deixa o NGINX em execução. A intenção abaixo já traz as alterações.

{{< lab-file "beta/terraform-http-echo/stack.yaml" "open" >}}

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/beta/terraform-http-echo/stack.yaml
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

{{< lab-example "end" >}}

## 8. Limpe o laboratório {#cleanup}

**Cluster existente**. Siga a [limpeza seletiva]({{< relref "/docs/getting-started/kind-cleanup" >}}). Preserve os componentes compartilhados.

**Kind criado no passo 1**. Este comando exclui o cluster e seus volumes.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

**Próximo laboratório:** [Sua primeira Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}}). Abra um terminal novo: o exemplo com duas Stacks usa a v0.9.2 e outro cluster.

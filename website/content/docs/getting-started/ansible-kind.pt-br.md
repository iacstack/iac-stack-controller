---
title: "Quickstart Kind + Ansible"
description: "Configure a página do NGINX com Ansible, revise a mudança e corrija drift."
weight: 11
---

O NGINX já está no ar quando o Ansible começa. Sua tarefa é publicar a página inicial. Você vai revisar a previsão de mudança, aprovar a gravação de `index.html` e simular uma edição manual. O próximo check mostra o desvio e pede outra aprovação.

O NGINX e o playbook acessam o mesmo PVC em um Kind de um nó. Um segundo volume temporário guarda o checkout. Você não precisa de SSH, conta de nuvem ou state do Terraform.

## 1. Prepare um Kind dedicado {#plugin-download}

Use Docker, Kind, Bash, curl, Helm 3+, kubectl e o [plugin 0.8.5]({{< relref "/docs/getting-started/install-cli" >}}). Use uma pasta vazia, Kubernetes 1.28 ou superior e o mesmo terminal. Pare se um comando falhar.

```bash
kind create cluster --name iacstack-ansible --wait 2m
kubectl config current-context
kubectl get storageclass
```

Confirme `kind-iacstack-ansible` e uma StorageClass padrão.

## 2. Escolha o motor {#step-2}

{{< engine-tabs >}}

{{< engine-part "argo" >}}

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
kubectl create namespace tekton
```

{{< engine-part "end" >}}

## 3. Monte o runner de exemplo {#step-3}

Este [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/Dockerfile) instala Ansible Core e copia a CLI de execução 0.8.5. Você pode usar [sua própria imagem e plugins]({{< relref "/docs/tutorials/custom-runner" >}}). Para reproduzir este exemplo, carregue a imagem local no Kind.

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/Dockerfile -o Dockerfile.ansible &&
  docker build -t iacstack-ansible:0.8.5 - < Dockerfile.ansible &&
  kind load docker-image iacstack-ansible:0.8.5 --name iacstack-ansible
```

## 4. Instale o controller e o exemplo {#step-4}

Use somente projetos confiáveis e dados públicos. O runner pode ler stacks e criar claims em qualquer namespace. A revisão fica no Workflow do Argo ou em um Secret imutável do Tekton. `values.yaml` registra o alias. `resources.yaml` cria RBAC, volume, Deployment e Service. `workflow.yaml` orquestra os [scripts da revisão fixada](https://github.com/iacstack/iac-stack-controller/tree/5123a9127b85f82a4cc05403095db8d275a4002f/scripts/ansible).

{{< engine-part "argo" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/argo/values.yaml
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/argo/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/argo/workflow.yaml
kubectl rollout status deployment/ansible-web -n argo --timeout=2m
```

{{< lab-file "ansible-kind/argo/values.yaml" >}}

{{< lab-file "ansible-kind/argo/resources.yaml" >}}

{{< lab-file "ansible-kind/argo/workflow.yaml" >}}

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/tekton/values.yaml
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/tekton/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/tekton/workflow.yaml
kubectl rollout status deployment/ansible-web -n tekton --timeout=2m
```

{{< lab-file "ansible-kind/tekton/values.yaml" >}}

{{< lab-file "ansible-kind/tekton/resources.yaml" >}}

{{< lab-file "ansible-kind/tekton/workflow.yaml" >}}

{{< engine-part "end" >}}

## 5. Declare a página {#step-5}

A intenção aponta para o [playbook](https://github.com/iacstack/iac-stack-controller/blob/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/playbook.yml) e fornece o texto em `spec.inputs.message`.

```bash
kubectl create -n iacstack-ansible -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/stack.yaml
```

{{< lab-file "ansible-kind/stack.yaml" >}}

## 6. Revise o check e aprove {#review}

O comando `plan` mostra o resumo produzido pelo playbook em modo check. O site continua sem a página até a aprovação.

```bash
kubectl wait -n iacstack-ansible iacstack/page-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan page-stack -n iacstack-ansible
```

Na primeira execução, espere `before: absent`, `changed: true` e a nova página com `Hello from Ansible`. Confira `/site/index.html`. Substitua `PLAN_ID` pelo ID que acabou de revisar.

```bash
kubectl iacstack approve page-stack -n iacstack-ansible --plan-id PLAN_ID
```

## 7. Confira a página e provoque drift {#verified}

O runner repete a checagem antes do claim e verifica a convergência após a escrita. Aguarde `Verified` e `Confirmed`.

```bash
kubectl wait -n iacstack-ansible iacstack/page-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m &&
  kubectl iacstack status page-stack -n iacstack-ansible
```

{{< engine-part "argo" >}}

```bash
kubectl get --raw /api/v1/namespaces/argo/services/ansible-web:80/proxy/
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl get --raw /api/v1/namespaces/tekton/services/ansible-web:80/proxy/
```

{{< engine-part "end" >}}

Espere `<h1>Hello from Ansible</h1>`. Para simular drift, altere o arquivo uma vez pelo Pod do NGINX.

{{< engine-part "argo" >}}

```bash
printf 'drift\n' | kubectl -n argo exec -i deployment/ansible-web -- tee /usr/share/nginx/html/index.html
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
printf 'drift\n' | kubectl -n tekton exec -i deployment/ansible-web -- tee /usr/share/nginx/html/index.html
```

{{< engine-part "end" >}}

O intervalo é de dois minutos. [Repita o passo 6](#review). Agora `before` contém o hash do arquivo alterado. Aprove a restauração com o novo ID e releia a página.

## 8. Remova o cluster de teste {#cleanup}

Exclua apenas o Kind descartável criado aqui. A imagem local continua disponível para outro teste.

```bash
test "$(kubectl config current-context)" = kind-iacstack-ansible &&
  kind delete cluster --name iacstack-ansible
```

[Veja como adaptar esse workflow]({{< relref "/docs/reference/ansible-argo" >}}).

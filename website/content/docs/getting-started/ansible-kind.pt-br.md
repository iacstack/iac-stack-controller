---
title: Quickstart Kind · Ansible
linkTitle: Quickstart Kind · Ansible
description: "Configure a página do NGINX com Ansible, revise a mudança e corrija drift."
weight: 11
---

O NGINX já está no ar quando o Ansible começa. Sua tarefa é publicar a página inicial. Você vai revisar a previsão de mudança, aprovar a gravação de `index.html` e simular uma edição manual. O próximo check mostra o desvio e pede outra aprovação.

O NGINX e o playbook acessam o mesmo PVC em um Kind de um nó. Um segundo volume temporário guarda o checkout. Você não precisa de SSH, conta de nuvem ou state do Terraform.

## 1. Prepare um Kind dedicado {#plugin-download}

Use Docker, Kind, Bash, curl, Helm 3+, kubectl e o [plugin 0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Use uma pasta vazia, Kubernetes 1.28 ou superior e o mesmo terminal. Pare se um comando falhar.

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

Use um cluster de teste sem CRDs antigas. O Helm não atualiza CRDs existentes.

Este [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/examples/ansible-nginx/Dockerfile.092) combina **Ansible Runner 2.4.3**, **Ansible Core 2.21.7** e a CLI de execução 0.9.2. Use o Docker com BuildKit. A imagem é local. Você também pode [usar sua própria imagem e plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

O playbook usa apenas módulos `ansible.builtin`. Se o projeto declarar [requisitos adicionais]({{< relref "/docs/reference/ansible-argo" >}}#requirements), a etapa de plano os instala logo após o checkout.

```bash
VERSION=v0.9.2
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/examples/ansible-nginx/Dockerfile.092 -o Dockerfile.ansible &&
  docker build -t iacstack-ansible-runner:"${VERSION#v}" - < Dockerfile.ansible &&
  kind load docker-image iacstack-ansible-runner:"${VERSION#v}" --name iacstack-ansible
```

## 4. Instale o controller e o exemplo {#step-4}

Use somente projetos confiáveis e dados públicos. O runner pode ler stacks e criar claims em qualquer namespace. Quem pode ler o Workflow do Argo ou o Secret imutável usado pelo laboratório com Tekton tem acesso ao texto da revisão.

`values.yaml` registra o alias. `resources.yaml` cria RBAC, volume, Deployment e Service. `workflow.yaml` orquestra os [scripts da revisão fixada](https://github.com/iacstack/iac-stack-controller/tree/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/ansible).

{{< engine-part "argo" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/argo/values.yaml
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/argo/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/argo/workflow.yaml
kubectl rollout status deployment/ansible-web -n argo --timeout=2m
```

{{< lab-file "v0.9.2/ansible-kind/argo/values.yaml" >}}

{{< lab-file "ansible-kind/argo/resources.yaml" >}}

{{< lab-file "v0.9.2/ansible-kind/argo/workflow.yaml" >}}

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/tekton/values.yaml
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/tekton/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/tekton/workflow.yaml
kubectl rollout status deployment/ansible-web -n tekton --timeout=2m
```

{{< lab-file "v0.9.2/ansible-kind/tekton/values.yaml" >}}

{{< lab-file "ansible-kind/tekton/resources.yaml" >}}

{{< lab-file "v0.9.2/ansible-kind/tekton/workflow.yaml" >}}

{{< engine-part "end" >}}

## 5. Declare a página {#step-5}

A intenção aponta para o [playbook](https://github.com/iacstack/iac-stack-controller/blob/fd0e102696a45594bf64928359b0e491782e6b8e/examples/ansible-nginx/playbook.yml) e fornece o texto em `spec.inputs.message`.

```bash
kubectl create -n iacstack-ansible -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/beta/ansible-kind/stack.yaml
```

{{< lab-file "beta/ansible-kind/stack.yaml" >}}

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
  kubectl get iacstack page-stack -n iacstack-ansible
kubectl get iacstack page-stack -n iacstack-ansible -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
```

A tabela mostra `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

{{< lab-example "Opcional · Consulte os eventos do Ansible Runner" >}}

Use os comandos antes do próximo ciclo de drift. A saída inclui eventos de tarefas como `runner_on_ok`. Procure `finished` para conferir o status, o código de retorno e a duração de cada fase.

```bash
kubectl iacstack logs page-stack -n iacstack-ansible --step plan --container main
kubectl iacstack logs page-stack -n iacstack-ansible --step apply --container main
```

O plano mostra `syntax` e `check`. Após a aprovação, veja `recheck`, `apply` e `verify`. A verificação deve terminar com êxito, sem novas alterações. Consulte [o que é registrado]({{< relref "/docs/reference/ansible-argo" >}}#events).

{{< lab-example "end" >}}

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

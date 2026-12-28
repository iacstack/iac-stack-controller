---
title: Quickstart · Kind · PVC
linkTitle: Kind · PVC
description: Crie a ServiceAccount hello-stack com OpenTofu.
weight: 10
---

**[Comece com Terraform e NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Publique uma página com duas réplicas, escale para cinco e aprove a correção do drift no IaC Stack. O guia inclui os dois planos e os logs dos dois applies.

## ServiceAccount · OpenTofu {#opentofu}

Crie a ServiceAccount hello-stack com OpenTofu. Use Bash, kubectl, Helm 3+, curl e jq em uma pasta vazia. Pare se houver erro.

Inicie o Docker com contêineres Linux. Tenha Kind 0.30.0 e KUBECONFIG apontando para um arquivo novo.

## 1. Prepare a sessão {#plugin-download}

**Obrigatório** · [Instale o kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e confira a versão.

{{< engine-tabs >}}

Escolha um motor antes de começar. Mantenha o mesmo terminal até o fim.

{{< engine-part "argo" >}}

Use a StorageClass padrão para state e planos. Use dados de exemplo. Quem lê o Workflow vê o plano.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

**Prévia para 0.8.5.** A plataforma precisa fornecer o [kit aprovado e o runner estendido]({{< relref "/docs/getting-started/adoption-kit" >}}), StorageClass POSIX privada e nós Linux compatíveis. O runner básico não inclui Python nem kubectl.

Habilite a aprovação CustomRun e proteja os Secrets de revisão.

{{< engine-part "end" >}}

```bash
set -eo pipefail
umask 077
: "${KUBECONFIG:?}"
test ! -e "$KUBECONFIG"
kind get clusters
```

Pare se o nome já estiver em uso.

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

## 2. Instale o motor de workflows {#step-2}

Pule os componentes que a plataforma já fornece.

{{< engine-part "argo" >}}

```bash
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook --timeout=5m
```

{{< engine-part "end" >}}

## 3. Instale o IaC Stack Controller {#step-3}

O padrão do chart é `watchAllNamespaces: true`. Estes valores limitam as stacks a `platform-system` e definem namespace e ServiceAccount de execução. Pule a instalação se o perfil já existir.

{{< engine-part "argo" >}}

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml -o values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Crie apenas os namespaces dedicados que faltam.

```bash
kubectl create namespace iacstack-quickstart
kubectl create namespace tekton-pvc
```

{{< lab-file "adoption/tekton-pvc-values.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/tekton-pvc-values.yaml -o values.yaml
```

{{< engine-part "end" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace -f values.yaml --wait
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackclaims.iacstack.io
```

## 4. Registre o workflow {#step-4}

{{< engine-part "argo" >}}

O arquivo cria a conta dedicada, permissões, PVC e template. Use apenas nomes livres.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/quickstart-manual.yaml -o workflow.yaml
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/tekton-pvc-access.yaml" >}}

{{< lab-file "adoption/tekton-pvc.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/tekton-pvc-access.yaml -o access.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/tekton-pvc.yaml -o workflow.yaml
```

Em `access.yaml`, substitua `STORAGE_CLASS`. Em `workflow.yaml`, substitua **todas** as ocorrências de `KIT_HTTPS_URL`, `KIT_COMMIT` (SHA completo) e `RUNNER_IMAGE_DIGEST` (imagem completa com digest).

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml
kubectl create -f access.yaml
```

```bash
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

## 5. Envie a intenção {#step-5}

{{< engine-part "argo" >}}

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml -o stack.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/pvc-intent.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/pvc-intent.yaml -o stack.yaml
```

Em `stack.yaml`, substitua `MODULE_COMMIT` pelo commit aprovado da raiz hello.

{{< engine-part "end" >}}

Crie apenas uma stack nova. Guarde o UID para a limpeza.

```bash
STACK_UID=$(kubectl create -f stack.yaml -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl iacstack status hello-stack -n platform-system
```

## 6. Revise e aprove o plano {#review}

Aguarde a tentativa atual. Leia a revisão inteira. Pare se houver erro ou divergência no digest.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
kubectl iacstack steps hello-stack -n platform-system
read -r GEN WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack hello-stack -o json |
  jq -er --arg uid "$STACK_UID" 'select(.metadata.uid==$uid and .metadata.generation==.status.observedGeneration) |
  .metadata.generation as $g | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID and (.approval.planID|length)>0) |
  [$g,.workflowUID,.approval.planID] | @tsv')
kubectl iacstack plan hello-stack -n platform-system
```

{{< engine-part "argo" >}}

Espere `1 to add, 0 to change, 0 to destroy`, hello-stack, Hello from Kind e montagem automática de token desabilitada.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Espere apenas `create: 1` no apply. Confira os commits da origem e dos scripts, os inputs e o destino real. A revisão resume as ações.

{{< engine-part "end" >}}

### Aprove esta tentativa {#decision}

Aprove somente o ID revisado em até uma hora. Se mudar, refaça o passo 6. O Controller ainda precisa autorizar a operação e o runner precisa obter o claim.

```bash
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
test "$STACK_UID:$GEN:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.metadata.generation}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

## 7. Confira o resultado {#verified}

Confirme `Verified / Confirmed` para esta tentativa. Guarde as evidências. Não repita um apply de resultado incerto.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status hello-stack -n platform-system
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.metadata.generation}:{.status.observedGeneration}:{.status.execution.workflowUID}:{.status.execution.reason}:{.status.execution.closure}')" = "$STACK_UID:$GEN:$GEN:$WORKFLOW_UID:Verified:Confirmed"
```

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.uid}{" "}{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Guarde o UID da conta. Confira a mensagem da intenção e `false`.

{{< engine-part "argo" >}}

[Drift opcional no Argo]({{< relref "/docs/tutorials/manual-drift" >}})

{{< engine-part "end" >}}

## 8. Destrua e limpe {#cleanup}

Troque `SERVICE_ACCOUNT_UID` pelo UID registrado e confirme o cluster. Com Retain, apagar apenas a stack mantém o recurso.

```bash
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')" = "SERVICE_ACCOUNT_UID"
kubectl -n platform-system patch iacstack hello-stack --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Repita o [passo 6](#review) com o **novo** Plan ID. Aprove só a exclusão deste alvo. Depois volte aqui.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.metadata.generation}:{.status.observedGeneration}:{.status.execution.workflowUID}:{.status.execution.reason}:{.status.execution.closure}')" = "$STACK_UID:$GEN:$GEN:$WORKFLOW_UID:Verified:Confirmed"
TARGET=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
test -z "$TARGET"
```

Só após confirmar o destroy e a ausência do alvo, remova os objetos que criou. Em caso de dúvida, preserve state e evidências.

```bash
test -n "$STACK_UID"
test "$(kubectl get -f stack.yaml -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl delete -f stack.yaml
```

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

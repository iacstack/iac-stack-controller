---
title: Quickstart Tekton · Kind com PVC
description: Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.
weight: 15
---

**v0.8.5 · Tekton Pipelines** Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.

Use uma pasta privada vazia no Bash em Linux/WSL amd64. Mantenha o terminal aberto e pare se algo falhar. Use kubectl, Helm 3+, curl, jq, unzip e sha256sum.

Use sed, commit revisado do kit HTTPS e digest de runner estendido compatível com 0.8.5 com Git, Python 3, kubectl e iacstack. A imagem base sozinha é insuficiente.

Use Docker e Kind em Linux amd64.

Reserve `tekton-pvc/qs-pvc`, dois PVCs e `iacstack-quickstart` para o alvo.

## 1. Prepare a sessão

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Instalar a CLI se necessário · v0.8.5" >}}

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

Use um cluster novo chamado tekton-lab.

```bash
set -euo pipefail
umask 077
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
export KUBECONFIG="$PWD/tekton-kind.yaml"
test ! -e "$KUBECONFIG"
kind create cluster --name tekton-lab --image kindest/node:v1.35.0 --kubeconfig "$KUBECONFIG" --wait 2m
CTX=kind-tekton-lab
PROFILE=pvc SC=standard
```

## 2. Instale o Tekton e o controller

Reutilize o perfil da plataforma se for compatível. Em cluster novo execute os painéis de instalação na ordem. Mantenha Controller e stacks em `platform-system`.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Preparar o kit e runner estendido" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Instalar Tekton Pipelines 1.18.0" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Instalar Controller, permissões e PVCs" >}}

{{< lab-file "tekton-lab/pvc-values.yaml" >}}

{{< lab-file "tekton-lab/pvc-prereqs.yaml" >}}

Em perfil pronto, confira a identidade do runner, as permissões e o armazenamento antes de seguir.

Confirme que o nome do alvo e o estado pertencem apenas a este lab.

## 3. Gere, valide e registre a Pipeline

O YAML recolhido é ilustrativo. Gere o `workflow.yaml` com seus valores e confira esse arquivo antes de aplicá-lo.

{{< lab-file "tekton-lab/kind-pipeline-example.yaml" >}}

```bash
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name tekton-hello --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class "$SC" \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output tekton-hello
kubectl iacstack contract validate "tekton-hello/workflow.yaml"
cat "tekton-hello/workflow.yaml"
```

Confira digest da imagem, revisão da origem, conta e backend. Registre a Pipeline revisada.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n tekton-pvc create -f "tekton-hello/workflow.yaml"
```

## 4. Envie a intenção da stack

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

Confira a intenção gerada antes de enviá-la. O `workflowRef.name` deve corresponder a `tekton-hello` e a origem deve usar o commit revisado do kit.

{{< lab-file "tekton-lab/pvc-stack.yaml" >}}

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Crie a stack e confira o status inicial. O PipelineRun vai aguardar sua decisão em um CustomRun.

```bash
STACK_UID=$(kubectl create -f "$SESSION/stack.yaml" -o jsonpath='{.metadata.uid}')
```

## 5. Revise o plano pendente {#review}

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
read -r WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack hello-stack -o json |
  jq -er --arg u "$STACK_UID" 'select(.metadata.uid==$u) | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID) | [.workflowUID,.approval.planID] | @tsv')
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
kubectl iacstack plan hello-stack -n platform-system
```

Confira operação, destino e revisões. Exija uma criação, uma exclusão no destroy ou só a atualização da tag no drift. O CustomRun aguarda a decisão.

### Decide once {#decision}

Aprove só o que revisou. Para recusar, use `reject` e pare. Se o contexto ou os IDs mudarem, reinicie a revisão. A autorização técnica e o claim do runner continuam obrigatórios.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$STACK_UID:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o json |
  jq -e --arg w "$WORKFLOW_UID" '.status.execution | select(.workflowUID==$w and .reason=="Verified" and .closure=="Confirmed") | {result,reason,closure}'
```

Exija `Ready` na criação ou `Destroyed` na remoção, com `Verified / Confirmed`. Pare diante de qualquer outro resultado.

## 6. Confira o recurso {#verified}

```bash
SA_UID=$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')
kubectl -n tekton-pvc get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Espere dois PVCs `Bound`, mensagem `Hello from Tekton` e `automount=false`.

## 7. Destrua e limpe {#cleanup}

Pare qualquer agendamento de teste. Retain mantém recursos se você apagar a stack primeiro.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')" = "$SA_UID"
kubectl -n platform-system patch iacstack hello-stack --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Repita a [etapa 5](#review) com **novos IDs** só para esta exclusão. Exija Destroyed, Verified e Confirmed. Preserve as evidências se houver dúvida.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.workflowUID}')" = "Destroyed:$WORKFLOW_UID"
ABSENT=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
test -z "$ABSENT"
kubectl -n platform-system delete iacstack hello-stack
kubectl -n tekton-pvc delete pipeline tekton-hello
```

{{< quickstart-section "/docs/getting-started/tekton-review" "tekton-kind-cleanup" "" >}}

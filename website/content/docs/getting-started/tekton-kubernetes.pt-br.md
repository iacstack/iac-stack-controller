---
title: Quickstart Tekton · Kubernetes com PVC
description: Crie uma ServiceAccount com OpenTofu em um cluster existente usando a StorageClass da plataforma.
weight: 16
---

**v0.8.5 · Tekton Pipelines** Crie uma ServiceAccount com OpenTofu em um cluster existente usando a StorageClass da plataforma.

Abra o Bash numa pasta vazia no Linux/WSL amd64 com kubectl, Helm 3+, curl, sed, jq, unzip e sha256sum. Pare se houver erro. Tenha em mãos **URL HTTPS do kit, SHA do commit e digest da imagem do runner estendido**. A imagem básica não inclui Python 3 nem kubectl. Esse caminho dispensa Argo.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Plataforma · prepare o kit e o runner se necessário" >}}

## 1. Conecte-se ao cluster e confira a CLI

Use o kubeconfig exclusivo de um cluster de testes. Confira o contexto atual antes de prosseguir.

```bash
set -euo pipefail
umask 077
read -rp 'Lab kubeconfig path: ' KUBECONFIG
test -f "$KUBECONFIG"
export KUBECONFIG
CTX=$(kubectl config current-context)
echo "$CTX"
PROFILE=pvc
```

Escolha uma StorageClass que provisione volumes ReadWriteOnce.

```bash
kubectl get nodes
kubectl get storageclass
read -rp 'StorageClass: ' SC
kubectl get storageclass "$SC"
```

Pule a instalação se `kubectl iacstack version` já mostra `kubectl-iacstack v0.8.5`.

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Instale o plugin v0.8.5" >}}

## 2. Instale o Tekton e o controller

Use os blocos de instalação só para os componentes que faltam no lab isolado. Se a plataforma já fornece perfil, conta do runner, RBAC e PVCs, confira os dados e pule a instalação do perfil.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Instale o Tekton Pipelines 1.18.0 em cluster novo" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Instale o controller, as permissões e os volumes em cluster novo" >}}

## 3. Gere, valide e registre a Pipeline

O YAML recolhido é ilustrativo. Gere o `workflow.yaml` com seus valores e confira esse arquivo antes de aplicá-lo.

{{< lab-file "tekton-lab/kubernetes-pipeline-example.yaml" >}}

```bash
WF=tekton-hello EXEC=tekton-pvc STACK=hello-stack
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name "$WF" --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class "$SC" \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
cat "$WF/workflow.yaml"
```

Confira o digest da imagem, o SHA, a conta e o backend. O teste C09 é offline. Após revisar, registre só a Pipeline no cluster.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 4. Envie a intenção da stack

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

Confira a intenção gerada antes de enviá-la. O `workflowRef.name` deve corresponder a `$WF` e a origem deve usar o commit revisado do kit.

{{< lab-file "tekton-lab/pvc-stack.yaml" >}}

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Crie a stack e confira o status inicial. O PipelineRun vai aguardar sua decisão em um CustomRun.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
```

## 5. Revise e aprove o plano

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

## 6. Confira o recurso {#verified}

```bash
SA_UID=$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Espere dois PVCs `Bound`, mensagem `Hello from Tekton` e `automount=false`.

## 7. Destrua o recurso e limpe o laboratório

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "tekton-kind-cleanup" >}}

---
title: Quickstart Tekton · Kind com PVC
description: Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.
weight: 15
---

**v0.8.5 · Tekton Pipelines** Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.

Abra o Bash numa pasta vazia no Linux/WSL amd64 com kubectl, Helm 3+, curl, sed, jq, unzip e sha256sum. Pare se houver erro. Tenha em mãos **URL HTTPS do kit, SHA do commit e digest da imagem do runner estendido**. A imagem básica não inclui Python 3 nem kubectl. Esse caminho dispensa Argo.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Plataforma · prepare o kit e o runner se necessário" >}}

## 1. Instale o plugin kubectl iacstack {#plugin-download}

{{< plugin-install >}}

Inicie o Docker. Pare se `tekton-lab` já existir. Use um kubeconfig separado para este cluster descartável.

```bash
set -euo pipefail
umask 077
```

{{< quickstart-extra "Instale o Kind se necessário" >}}

```sh
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
kind get clusters
export KUBECONFIG="$PWD/tekton-kind.yaml"
test ! -e "$KUBECONFIG"
```

Se o nome estiver livre, crie o cluster.

```bash
kind create cluster --name tekton-lab --image kindest/node:v1.35.0 --kubeconfig "$KUBECONFIG" --wait 2m
CTX=kind-tekton-lab
test "$(kubectl config current-context)" = "$CTX"
kubectl get nodes
kubectl get storageclass standard
PROFILE=pvc SC=standard
```

## 2. Instale o motor de workflows {#step-2}

{{< engine-tabs "2" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

## 3. Instale o IaC Stack Controller {#step-3}

{{< engine-tabs "3" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" >}}

## 4. Gere, valide e registre a Pipeline {#step-4}

{{< engine-tabs "4" "kind" >}}

O YAML recolhido é ilustrativo. Gere o `workflow.yaml` com seus valores e confira esse arquivo antes de aplicá-lo.

{{< lab-file "tekton-lab/kind-pipeline-example.yaml" >}}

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

## 5. Envie a intenção da stack {#step-5}

{{< engine-tabs "5" "kind" >}}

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

## 6. Revise e aprove o plano {#step-6}

{{< engine-tabs "6" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

## 7. Confira o recurso {#verified}

{{< engine-tabs "7" "kind" >}}

```bash
SA_UID=$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Espere dois PVCs `Bound`, mensagem `Hello from Tekton` e `automount=false`.

## 8. Destrua o recurso e limpe o laboratório {#step-8}

{{< engine-tabs "8" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "" >}}

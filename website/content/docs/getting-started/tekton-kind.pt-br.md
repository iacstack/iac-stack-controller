---
title: Quickstart Tekton · Kind com PVC
description: Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.
weight: 15
---

**v0.8.6 · Tekton Pipelines** Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.

Abra o Bash numa pasta vazia no Linux/WSL amd64 ou ARM64 com kubectl, Helm 3+, curl, sed, jq, unzip e sha256sum. Pare se houver erro. Tenha em mãos **URL HTTPS do kit, SHA do commit e digest da imagem do runner estendido**. A imagem básica não inclui Python 3 nem kubectl. Esse caminho dispensa Argo.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Plataforma · prepare o kit e o runner se necessário" >}}

## 1. Conecte-se ao cluster e confira a CLI

Inicie o Docker. Pare se `tekton-lab` já existir. Use um kubeconfig separado para este cluster descartável.

{{< quickstart-extra "Instale o Kind se necessário" >}}

```sh
set -e
case "$(uname -m)" in
  x86_64) ARCH=amd64; SUM=517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889 ;;
  aarch64|arm64) ARCH=arm64; SUM=7ea2de9d2d190022ed4a8a4e3ac0636c8a455e460b9a13ccf19f15d07f4f00eb ;;
  *) exit 1 ;;
esac
curl -fsSL "https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-$ARCH" -o kind-linux
printf '%s  kind-linux\n' "$SUM" | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
set -euo pipefail
umask 077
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

Pule a instalação se `kubectl iacstack version` já mostra `kubectl-iacstack v0.8.6`.

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Instale o plugin v0.8.6" >}}

## 2. Instale o Tekton e o controller

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" >}}

## 3. Gere, valide e registre a Pipeline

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

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "" >}}

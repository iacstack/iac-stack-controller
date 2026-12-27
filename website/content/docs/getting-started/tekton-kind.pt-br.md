---
title: Quickstart Tekton · Kind com PVC
description: Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.
weight: 15
---

**v0.8.0 · Tekton Pipelines** Crie uma ServiceAccount no Kind com OpenTofu, aprovação manual e PVCs locais.

## 1. Confira os pré-requisitos e instale a CLI

Use uma sessão Bash Linux/WSL amd64, Git, jq, curl, kubectl, Helm, unzip e sha256sum. Para preparar o kit local, tenha Terraform e OpenTofu instalados. A imagem do runner precisa de Python 3, Git, kubectl, iacstack 0.8.0 e a ferramenta IaC correspondente. As imagens básicas publicadas ainda não incluem todas essas dependências; use uma imagem compatível fornecida pela plataforma, fixada por digest. Tenha um repositório Git HTTPS autorizado para o kit.

Se o plugin v0.8.0 ainda não estiver instalado, siga abaixo. Caso contrário, confira sua versão e pule a reinstalação.

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" >}}

### Instale o Kind e crie o cluster

Confira que Docker está em execução. Se o Kind não estiver instalado, instale a versão 0.30.0 em Linux/WSL amd64.

```sh
set -e
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

Crie um cluster descartável. Pare se o nome já existir.

```bash
kind get clusters
kind create cluster --name tekton-lab --image kindest/node:v1.35.0
test "$(kubectl config current-context)" = kind-tekton-lab
kubectl get storageclass standard
PROFILE=pvc
SC=standard
```

## 2. Instale o Tekton e prepare o controller

Se o Tekton Pipelines ainda não estiver instalado, use a release oficial 1.18.0 num cluster de laboratório isolado. Se já existir, confira a versão e os CRDs; não modifique uma instalação compartilhada.

```sh
set -e
curl -fsSL https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml -o tekton-release-v1.18.0.yaml
printf '%s\n' '029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f  tekton-release-v1.18.0.yaml' | sha256sum -c -
kubectl apply -f tekton-release-v1.18.0.yaml
kubectl -n tekton-pipelines wait --for=condition=Available deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook --timeout=5m
kubectl get crd pipelines.tekton.dev pipelineruns.tekton.dev taskruns.tekton.dev customruns.tekton.dev
```

Antes de preparar o kit, defina `KIT_URL` com a URL Git HTTPS autorizada e `RUNNER_IMAGE` com o digest da imagem compatível. O checkout do controller, o repositório do kit e o repositório da Pipeline são separados. Após revisar os arquivos do kit, disponibilize ao runner pela plataforma e defina `KIT_SHA` com o commit imutável.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-s3-prereqs" >}}

## 3. Gere, valide e registre a Pipeline

Se quiser visualizar a Pipeline completa, com suas tasks e steps, abra o YAML de [referência gerado pela CLI v0.8.0](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/tekton-lab/kind-pipeline-example.yaml). Os valores de imagem, revisão Git e ambiente são ilustrativos. **Não aplique essa cópia.** O comando abaixo gera o `workflow.yaml` correto com os seus valores.

{{< lab-file "tekton-lab/kind-pipeline-example.yaml" >}}

```bash
set -euo pipefail
kubectl config current-context
WF=tekton-hello EXEC=tekton-pvc STACK=hello-stack
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name "$WF" --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class standard \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
git add -- "$WF"
git diff --cached -- "$WF"
```

Confira o digest da imagem, o SHA, a conta e o backend. O teste C09 é offline. Após revisar, registre só a Pipeline no cluster.

```bash
git commit -m "Register $WF" -- "$WF"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 4. Envie a intenção da stack

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

Se quiser visualizar a intenção completa, abra o YAML do [exemplo no repositório](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/tekton-lab/pvc-stack.yaml). O comando abaixo gera o arquivo local com os valores do seu ambiente.

{{< lab-file "tekton-lab/pvc-stack.yaml" >}}

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$LAB/pvc-stack.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system --verbose
```

## 5. Revise e aprove o plano

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

## 6. Confira a execução e o recurso

```bash
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Espere dois PVCs `Bound`, mensagem `Hello from Tekton` e `automount=false`.

## 7. Drift opcional, destroy e limpeza

O teste de drift documentado para Tekton usa EKS/S3. Neste laboratório PVC, siga diretamente à destruição.

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "" >}}

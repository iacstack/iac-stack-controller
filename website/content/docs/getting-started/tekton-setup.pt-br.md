---
title: Tekton · preparo da plataforma
description: Prepare os pré-requisitos de um Quickstart com aprovação manual.
weight: 18
---

**v0.8.5** Escolha o guia do seu cluster. Cada um já inclui as etapas abaixo. Prepare o kit uma vez se a plataforma ainda não fornecer um.

[Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## O que a plataforma fornece {#tekton-before}

Use um cluster isolado. Com Tekton, o Argo é dispensável. A stack fica em `platform-system` e a execução em `tekton-pvc` ou `tekton-s3`. Instale um perfil nativo por namespace de stacks.

## Pré-requisitos {#tekton-prereqs}

Use o [plugin v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e um runner Linux/amd64 com Git, Python 3, kubectl, `iacstack` e OpenTofu 1.13.11 (PVC) ou Terraform 1.17.2 (S3). As imagens básicas publicadas não incluem Python nem kubectl. Garanta escrita sem root e locks POSIX nos PVCs. O lab usa o grupo `10001`. Confira o agendamento dos volumes e restrinja quem pode criar Pods ou ler os Secrets de revisão.

## Prepare o kit e o runner uma vez {#tekton-kit}

Em **outro terminal**, abra uma pasta vazia com Git, jq e a ferramenta do seu lab (OpenTofu para PVC ou Terraform para S3). Use um repositório Git HTTPS novo e vazio, autorizado para o kit. Os Pods precisam acessá-lo sem login interativo nem redirecionamento. Mantenha credenciais fora da URL. O gerador fornece o backend.

```bash
set -euo pipefail
read -rp 'Kit Git URL (HTTPS): ' KIT_URL
git clone --depth 1 --branch v0.8.5 https://github.com/iacstack/iac-stack-controller.git controller
SRC="$PWD/controller"
LAB="$SRC/website/static/examples/tekton-lab"
git clone "$KIT_URL" kit
cd kit
read -rp 'State backend (pvc/s3): ' BACKEND
case "$BACKEND" in
  pvc) MODULE=hello TOOL=tofu ;;
  s3)  MODULE=sg TOOL=terraform ;;
  *) exit 1 ;;
esac
mkdir workflow "$MODULE"
cp "$SRC/examples/orchestration/v1/governed.py" .
cp "$SRC/examples/orchestration/v1/workflow/"{runner.py,policy.py} workflow/
jq -n --arg url "$KIT_URL" --arg module "$MODULE" \
  '{quickstart:{repository:$url,modules:[$module],environment:"lab"}}' > workflow/platform.json
if [[ "$BACKEND" == pvc ]]; then
  sed '/backend "local"/d' "$LAB/../kind-lab/pvc-module/main.tf" > hello/main.tf
else
  sed '/backend "s3"/d;s/iacstack-lab-sg/iacstack-lab-manual-sg/g' \
    "$LAB/../eks-lab/terraform/security-group/main.tf" > sg/main.tf
fi
"$TOOL" -chdir="$MODULE" init -backend=false -input=false
git add governed.py workflow/{runner.py,policy.py,platform.json} "$MODULE"/{main.tf,.terraform.lock.hcl}
git diff --cached
cd ..
```

Revise os arquivos em staging em `kit`. Publique-os pelo fluxo Git da plataforma, sem state, planos, credenciais ou `.terraform`. Use o SHA completo do commit publicado para scripts e módulo. A chave `quickstart` em `workflow/platform.json` liga a intenção a `hello` (PVC) ou `sg` (S3).

Para o runner de laboratório, selecione `e2e-runner-opentofu` ou `e2e-runner-terraform` no [Dockerfile da release](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/Dockerfile). Faça o build a partir de `controller` pelo processo da plataforma. Esses alvos ficam fora da distribuição publicada. Confirme que os nós acessam a imagem pelo digest aprovado. Volte ao quickstart com a URL do repositório, o commit e a referência da imagem.

## Instale o Tekton Pipelines {#tekton-install}

Use este bloco apenas em cluster de laboratório novo. Se já houver uma instalação compatível, siga direto para a verificação dos CRDs.

```sh
set -e
curl -fsSL https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml -o tekton-release-v1.18.0.yaml
printf '%s\n' '029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f  tekton-release-v1.18.0.yaml' | sha256sum -c -
kubectl apply -f tekton-release-v1.18.0.yaml
kubectl -n tekton-pipelines wait --for=condition=Available deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook --timeout=5m
```

## Confira o motor e fixe as versões {#tekton-pin}

Mantenha o mesmo terminal. Informe os três valores da plataforma. O repositório HTTPS contém os scripts em `workflow` e o módulo aprovado. Use um commit de 40 caracteres e uma imagem terminada em `@sha256:…`.

```bash
read -rp 'Kit Git URL (HTTPS): ' KIT_URL
read -rp 'Kit commit: ' KIT_SHA
read -rp 'Runner image (repo@sha256:...): ' RUNNER_IMAGE
[[ "$KIT_URL" =~ ^https://[a-zA-Z0-9.-]+/[a-zA-Z0-9._/-]+$ ]]
[[ "$KIT_SHA" =~ ^[a-f0-9]{40}$ ]]
[[ "$RUNNER_IMAGE" =~ @sha256:[a-f0-9]{64}$ ]]
SESSION=$(mktemp -d)
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/tekton-lab
curl -fsSL "$LAB/$PROFILE-stack.yaml" -o "$SESSION/intent.yaml"
```

## Instale o perfil do controller {#tekton-profile}

Use apenas num laboratório novo. Confirme que os namespaces são exclusivos do teste. O [digest da release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5) fixa o controller. Confira a conta do runner, as permissões e a StorageClass antes de criar os recursos.

```bash
read -rp 'Controller v0.8.5 digest (sha256:...): ' CTRL_DIGEST
[[ "$CTRL_DIGEST" =~ ^sha256:[a-f0-9]{64}$ ]]
curl -fsSL "$LAB/$PROFILE-values.yaml" -o "$SESSION/values.yaml"
curl -fsSL "$LAB/$PROFILE-prereqs.yaml" | sed "s/LAB_STORAGE_CLASS/$SC/g" > "$SESSION/prereqs.yaml"
cat "$SESSION/values.yaml" "$SESSION/prereqs.yaml"
```

Prossiga apenas em um ambiente vazio. Aguarde o Helm indicar `deployed`.

```bash
test "$(kubectl config current-context)" = "$CTX"
if [[ "$PROFILE" == pvc ]]; then kubectl create namespace iacstack-quickstart; fi
kubectl create namespace "tekton-$PROFILE"
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace \
  -f "$SESSION/values.yaml" --set-string image.digest="$CTRL_DIGEST" --wait --timeout 5m
kubectl create -f "$SESSION/prereqs.yaml"
```

## Dê ao runner acesso à VPC de teste e ao S3 {#tekton-s3-prereqs}

Só o operador autorizado com IAM e PassRole pode criar uma role temporária para `tekton-s3/qs-s3`. Confira as políticas preenchidas. Restrinja a confiança a este cluster, namespace e conta. A política de EC2 limita as alterações à VPC de teste e aos grupos com as tags do lab. No S3, a role acessa o state em `states/tekton-qs/` e pode excluir apenas locks.

```bash
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
for policy in trust ec2 state; do
  curl -fsSL "$LAB/$policy.json" |
    sed -e "s|LAB_CLUSTER_ARN|$ARN|g" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/g" \
        -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
        -e "s/LAB_VPC_ID/$VPC_ID/g" -e "s/LAB_STATE_BUCKET/$BUCKET/g" > "$SESSION/$policy.json"
  jq . "$SESSION/$policy.json"
done
```

Use `trust.json` como política de confiança e apenas `ec2.json` e `state.json` para as permissões. A plataforma deve associar a role via EKS Pod Identity com tags de sessão habilitadas. Confira a associação antes de enviar a stack. Espere uma única role correspondente.

```bash
ROLE_NAME="tekton-qs-$(date +%s)"
ROLE_ARN=$(aws iam create-role --role-name "$ROLE_NAME" --assume-role-policy-document "file://$SESSION/trust.json" --query Role.Arn --output text)
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document "file://$SESSION/ec2.json"
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-state --policy-document "file://$SESSION/state.json"
ASSOC_ID=$(aws eks create-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --namespace tekton-s3 --service-account qs-s3 --role-arn "$ROLE_ARN" --query association.associationId --output text)
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

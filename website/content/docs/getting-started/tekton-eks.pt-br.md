---
title: Quickstart Tekton · EKS com S3
description: Crie um Security Group sem regras com Terraform e use o S3 como backend do state.
weight: 17
---

**v0.8.0 · Tekton Pipelines** Crie um Security Group sem regras com Terraform e use o S3 como backend do state.

## 1. Confira os pré-requisitos e instale a CLI

Use uma sessão Bash Linux/WSL amd64, Git, jq, curl, kubectl, Helm, unzip e sha256sum. Para preparar o kit local, tenha Terraform e OpenTofu instalados. A imagem do runner precisa de Python 3, Git, kubectl, iacstack 0.8.0 e a ferramenta IaC correspondente. As imagens básicas publicadas ainda não incluem todas essas dependências; use uma imagem compatível fornecida pela plataforma, fixada por digest. Tenha um repositório Git HTTPS autorizado para o kit.

Se o plugin v0.8.0 ainda não estiver instalado, siga abaixo. Caso contrário, confira sua versão e pule a reinstalação.

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" >}}

### Confira o cluster existente

Use um cluster de laboratório isolado; não use um cluster de produção. Confira o contexto, os nós e a StorageClass.

```bash
kubectl config current-context
kubectl get nodes
kubectl get storageclass
read -rp "StorageClass: " SC
kubectl get storageclass "$SC"
PROFILE=s3
```

Use EKS com Pod Identity e uma VPC de laboratório. Confira a conta e região AWS e prepare um bucket privado, criptografado e versionado. O PVC guarda o plano; o estado fica no S3.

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

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "" >}}

## 3. Gere, valide e registre a Pipeline

Se quiser visualizar a Pipeline completa, com suas tasks e steps, abra o YAML de [referência gerado pela CLI v0.8.0](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/tekton-lab/eks-pipeline-example.yaml). Os valores de imagem, revisão Git e ambiente são ilustrativos. **Não aplique essa cópia.** O comando abaixo gera o `workflow.yaml` correto com os seus valores.

{{< lab-file "tekton-lab/eks-pipeline-example.yaml" >}}

```bash
set -euo pipefail
kubectl config current-context
WF=tekton-sg EXEC=tekton-s3 STACK=manual-approval-security-group
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --name "$WF" --preset manual-approval --service-account qs-s3 \
  --backend s3 --region "$AWS_REGION" --bucket "$BUCKET" --state-prefix states/tekton-qs \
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

Se quiser visualizar a intenção completa, abra o YAML do [exemplo no repositório](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/tekton-lab/s3-stack.yaml). O comando abaixo gera o arquivo local com os valores do seu ambiente.

{{< lab-file "tekton-lab/s3-stack.yaml" >}}

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$LAB/s3-stack.yaml" > "$SESSION/stack.yaml"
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
aws ec2 describe-security-groups --region "$AWS_REGION" \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,length(IpPermissions),length(IpPermissionsEgress),Tags]'
```

Exija um único grupo com zero regras de entrada e saída. Confira o state e o teste opcional de drift abaixo.

## 7. Drift opcional, destroy e limpeza

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-state" "" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "tekton-kind-cleanup" >}}

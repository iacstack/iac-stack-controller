---
title: Tekton · preparo da plataforma
description: Prepare os pré-requisitos de um Quickstart com aprovação manual.
weight: 18
---

**v0.8.0** A plataforma prepara um perfil de cada vez. O operador segue um dos três guias curtos.

[Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## Antes de começar {#tekton-before}

Este é o preparo da plataforma, não o roteiro curto do operador. Na primeira instalação, reserve tempo para preparar a imagem do runner e o kit. Se a plataforma já fornece imagem compatível, revisão Git do kit, perfil do controller e sessão privada, pule esse preparo local e vá diretamente ao Quickstart correspondente. Não substitua o runner do lab por uma imagem não validada.

## Pré-requisitos {#tekton-prereqs}

- Use Bash com `set -euo pipefail`, Git, jq, kubectl, Helm e o [plugin 0.8.0]({{< relref "/docs/getting-started/install-cli" >}}). Defina `SRC` como o caminho absoluto do checkout aprovado que contém estes exemplos.
- Use um cluster de laboratório com Tekton Pipelines v1, TaskRun e CustomRun. A referência é Tekton 1.18.0. Para Kind, crie um laboratório com `kind create cluster --name tekton-lab --image kindest/node:v1.35.0` e confira a classe `standard`. Para Kubernetes ou EKS, use a classe aprovada no cluster existente.
- Defina `RUNNER_IMAGE` com um digest `registry/repo@sha256:…` Linux/amd64 que inclua Python 3, Git, kubectl, iacstack 0.8.0 e OpenTofu 1.13.11 (PVC) ou Terraform 1.17.2 (S3). Confira a imagem por digest no nó se usar `kind load`. As imagens básicas podem não ter as ferramentas do kit.
- O runner sem privilégios deve escrever nos PVCs e usar locks POSIX. Garanta agendamento compatível dos pods e volumes. No laboratório, o grupo de arquivos foi `10001`. Isole o namespace de execução. A conta do runner cria a revisão imutável, o operador autorizado lê essa revisão e cria a aprovação.
- Defina `KIT_URL` como uma URL Git HTTPS confiável e `KIT_SHA` como um commit de 40 caracteres hexadecimais em minúsculas, acessível aos pods. Não inclua credenciais na URL. Defina `SC` e escolha `PROFILE=pvc` ou `PROFILE=s3`.

Se a plataforma já entregou o perfil, o kit e o diretório privado `SESSION`, use as variáveis fornecidas e siga direto para o Quickstart. O kit e o workflow são repositórios distintos. Em `$LAB` use os arquivos de `$SRC/website/static/examples/tekton-lab`.

## Fixe a versão dos arquivos {#tekton-pin}

Use uma pasta nova. O pacote do chart vem do GHCR. Copie o digest do **controller** das [notas da release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0). O digest do chart é diferente.

```bash
set -euo pipefail
git clone --depth 1 --branch v0.8.0 https://github.com/iacstack/iac-stack-controller.git controller
SRC="$PWD/controller"
LAB="$SRC/website/static/examples/tekton-lab"
CTRL_REPO=ghcr.io/iacstack/iacstack-controller
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.0
CHART="$PWD/iacstack-controller-0.8.0.tgz"
read -rp 'Controller digest (sha256:...): ' CTRL_DIGEST
[[ "$CTRL_DIGEST" =~ ^sha256:[a-f0-9]{64}$ ]]
kubectl get crd pipelines.tekton.dev pipelineruns.tekton.dev taskruns.tekton.dev customruns.tekton.dev
kubectl get storageclass
```

As imagens básicas dos runners não incluem Python e kubectl. Use um runner aprovado com essas ferramentas. Para reproduzir o ambiente de testes, a plataforma pode construir as imagens de laboratório com os targets `e2e-runner-opentofu` e `e2e-runner-terraform` do [Dockerfile da versão](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/Dockerfile). Essas imagens são locais e não fazem parte do pacote publicado. Para o cluster, fixe em `RUNNER_IMAGE` o digest acessível aos nós. O digest deve corresponder à ferramenta do perfil. Confira a disponibilidade no namespace de execução.

## Conteúdo do repositório do kit {#tekton-kit}

A plataforma mantém o kit e as duas raízes em um repositório revisado. Para preparar uma nova revisão, a partir da raiz vazia desse repositório, use o bloco abaixo com as duas ferramentas instaladas. Os exemplos vêm do checkout do controller. O gerador fornece o backend.

```bash
LAB="$SRC/website/static/examples/tekton-lab"
mkdir workflow hello sg
cp "$SRC/examples/orchestration/v1/governed.py" .
cp "$SRC/examples/orchestration/v1/workflow/"{runner.py,policy.py} workflow/
jq -n --arg url "$KIT_URL" \
  '{quickstart:{repository:$url,modules:["hello","sg"],environment:"lab"}}' > workflow/platform.json
sed '/backend "local"/d' "$LAB/../kind-lab/pvc-module/main.tf" > hello/main.tf
sed '/backend "s3"/d;s/iacstack-lab-sg/iacstack-lab-manual-sg/g' \
  "$LAB/../eks-lab/terraform/security-group/main.tf" > sg/main.tf
tofu -chdir=hello init -backend=false -input=false
terraform -chdir=sg init -backend=false -input=false
git add governed.py workflow/{runner.py,policy.py,platform.json} {hello,sg}/{main.tf,.terraform.lock.hcl}
git diff --cached
```

Após revisão, disponibilize apenas esses arquivos pelo processo Git da plataforma. Fixe o mesmo SHA no workflow e na intenção. Não inclua `.terraform`, planos, state ou credenciais. `hello` usa o provider Kubernetes 2.38.0. `sg` usa o módulo público [security-group 4.13.0](https://github.com/terraform-aws-modules/terraform-aws-security-group/tree/v4.13.0) e hashicorp/aws 5.89.0.

## Instale o perfil {#tekton-profile}

Em uma instalação nova, defina `CHART` como o pacote Helm aprovado, `CTRL_REPO` como o repositório do controller e `CTRL_DIGEST` como o digest `sha256:…`. Para uma instalação existente, integre os valores em uma mudança revisada antes de registrar a intenção. Só pode haver um perfil nativo por namespace de stacks. No mesmo EKS termine Kubernetes antes de trocar o perfil para S3. Preserve os valores anteriores para restauração.

```bash
set -euo pipefail
kubectl config current-context
LAB="$SRC/website/static/examples/tekton-lab"
SESSION=$(mktemp -d)
kubectl get storageclass "$SC"
case "$PROFILE" in
  pvc) kubectl create namespace iacstack-quickstart ;;
  s3) : ;;
  *) exit 1 ;;
esac
kubectl create namespace "tekton-$PROFILE"
helm install iacstack-controller "$CHART" -n platform-system --create-namespace \
  -f "$LAB/$PROFILE-values.yaml" --set image.repository="$CTRL_REPO",image.digest="$CTRL_DIGEST" --wait
sed "s/LAB_STORAGE_CLASS/$SC/g" "$LAB/$PROFILE-prereqs.yaml" > "$SESSION/prereqs.yaml"
kubectl create -f "$SESSION/prereqs.yaml"
```


## Somente EKS/S3 {#tekton-s3-prereqs}

No percurso de S3 forneça `AWS_REGION`, `AWS_ACCOUNT_ID`, `VPC_ID` e `BUCKET`. Exija VPC de laboratório, bucket dedicado privado versionado com criptografia, e ausência de outro `iacstack-lab-manual-sg` nessa VPC. A plataforma associa uma role temporária à ServiceAccount `tekton-s3/qs-s3` por EKS Pod Identity. Restrinja a confiança ao cluster, namespace e conta de serviço. Limite o EC2 ao grupo de laboratório nessa VPC com as tags `Project=iacstack-lab` e `Purpose=aws-sg-validation`. Use os modelos revisados abaixo. A região e a conta dos modelos devem corresponder às da sessão.

Em `$LAB`, substitua os marcadores `LAB_*` de `trust.json`, `ec2.json` e `state.json` pelos valores verificados antes de usar os modelos. O runner pode revogar a saída padrão, sem conceder regras. O state usa `states/tekton-qs/`. A permissão de exclusão de objetos vale só para locks.

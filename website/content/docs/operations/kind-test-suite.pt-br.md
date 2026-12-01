---
title: Suíte de testes em Kind
weight: 20
---

O harness Python serve para desenvolvimento e testes de regressão. PRs relevantes executam smoke do quickstart com OpenTofu; a matriz completa Terraform/OpenTofu roda diariamente, manualmente e antes da release (ou reaproveita resultado validado do mesmo commit). Veja [estratégia CI](https://github.com/iacstack/iac-stack-controller/blob/main/docs/ci-validation.md). Ele instala o Argo e as fixtures de teste, executa as verificações e pode manter o cluster para inspeção.

## 1. Prepare o laboratório

Instale Docker com Buildx, Kind, kubectl, Helm, Git e Python 3. Confira se o Docker está executando. Use um terminal separado para o laboratório.

```bash
git clone https://github.com/iacstack/iac-stack-controller.git
cd iac-stack-controller
python3 -m venv .venv
. .venv/bin/activate
python -m pip install PyYAML
```

## 2. Execute sua primeira stack

```bash
python tests/e2e/run.py --engine tofu --scenario independent --keep-cluster
```

Use `--engine terraform` para rodar o mesmo lab com Terraform. O harness cria um cluster com nome único e imprime o nome e o kubeconfig. Guarde os dois para inspecionar e limpar o lab.

Use `--scenario quickstart` para validar instalação, upgrade, rollback e desinstalação por Helm.

## 3. Acompanhe o resultado

Defina `KUBECONFIG` e `LAB_CLUSTER` com os valores impressos pelo comando anterior.

```bash
kubectl config current-context
kubectl -n platform-system get iacstack
kubectl -n argo-workflows get workflow
kubectl -n e2e-target get configmap independent -o yaml
```

Procure a stack `independent` e o ConfigMap correspondente. O cenário também verifica uma alteração de input e a correção de drift. Siga para [Primeiros passos]({{< relref "/docs/getting-started" >}}) para o tutorial com manifests.

## 4. Limpe o laboratório

```bash
kind delete cluster --name "$LAB_CLUSTER"
```

O cluster contém o state, os workloads e as fixtures do lab. Mantenha-o ativo enquanto fizer o tutorial de aprovação manual.

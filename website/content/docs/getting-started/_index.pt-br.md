---
title: Primeiros passos
description: Instale o controller e reconcilie sua primeira stack em um laboratório.
weight: 10
---

Comece com um cluster Kind isolado. O guia usa o harness da importação standalone para construir as imagens, instalar o Argo Workflows e o controller e executar uma stack que gerencia um ConfigMap. O próprio Kubernetes guarda o state. O chart de release e os tutoriais empacotados seguem em preparação.

## 1. Prepare o laboratório

Instale Docker com Buildx, Kind, kubectl, Helm, Git e Python 3. Confira se o Docker está executando. Use um terminal separado para o laboratório.

```bash
git clone --branch import-standalone-controller https://github.com/iacstack/iac-stack-controller.git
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

## 3. Acompanhe o resultado

Defina `KUBECONFIG` e `LAB_CLUSTER` com os valores impressos pelo comando anterior.

```bash
kubectl config current-context
kubectl -n platform-system get iacstack
kubectl -n argo-workflows get workflow
kubectl -n e2e-target get configmap independent -o yaml
```

Procure a stack `independent` e o ConfigMap correspondente. O cenário também verifica uma alteração de input e a correção de drift. Siga para [Aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}}) para reproduzir a alteração manualmente.

## 4. Limpe o laboratório

```bash
kind delete cluster --name "$LAB_CLUSTER"
```

O cluster contém o state, os workloads e as fixtures do lab. Mantenha-o ativo enquanto fizer os tutoriais de aplicação direta, aprovação manual e OPA.

## Use uma instalação existente do Argo Workflows

Confirme quais namespaces o Argo observa e se os CRDs de Workflow e WorkflowTemplate estão estabelecidos. Instale o IaC Stack Controller separadamente e aplique o WorkflowTemplate de laboratório ou o da sua equipe, com a ServiceAccount correspondente. O [guia de instalação a partir do código](https://github.com/iacstack/iac-stack-controller/blob/import-standalone-controller/docs/development-quickstart.md#use-an-existing-argo-workflows-installation) mostra o caminho atual com Kustomize.

Na distribuição por Helm, Argo Workflows e IaC Stack Controller usam releases próprias. Em um cluster novo, instale o Argo primeiro e aguarde ficar saudável. Se o Argo já existe, comece pela instalação do controller. Os dois caminhos registram o workflow e depois criam a primeira stack.

[Arquitetura]({{< relref "/docs/architecture" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}})

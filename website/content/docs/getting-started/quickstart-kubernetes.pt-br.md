---
title: Quickstart em Kubernetes existente
description: Use OpenTofu e aprovação manual em um cluster de testes que você já tem.
weight: 9
---

**Prévia da v0.7.0.** Aguarde a homologação e publicação do plugin, chart e runner. Este laboratório cria uma ServiceAccount no Kubernetes. Dispensa identidade de nuvem. Volumes e nós podem gerar custos.

Use um cluster de testes exclusivo, local ou gerenciado. AKS, EKS e GKE são exemplos de ambientes a avaliar. A homologação por provedor está pendente. Para um Security Group real no EC2, use o [EKS em sandbox]({{< relref "/docs/eks-labs" >}}).

## 1. Confira o alvo

[Instale o plugin]({{< relref "/docs/getting-started/install-cli" >}}). Use Helm 3+, nós Linux AMD64 e permissão para instalar CRDs e RBAC. Libere a saída para GitHub, GHCR, Argo e provedores do OpenTofu. Use dados de exemplo. Quem lê o Workflow pode ver o plano.

Use um terminal Bash e um kubeconfig exclusivo. Confira o contexto exato antes de instalar qualquer recurso. Pare se houver erro.

```bash
set -e
CTX=$(kubectl config current-context)
echo "$CTX"
kubectl get nodes
kubectl get storageclass
IN_USE=$(kubectl get namespace argo-workflows platform-system iacstack-quickstart --ignore-not-found -o name)
test -z "$IN_USE"
kubectl get crd -o name
```

Exija nós Ready e StorageClass padrão para dois volumes de 1 Gi. **Pare** se algum namespace já existir (`argo-workflows`, `platform-system`, `iacstack-quickstart`). Use um cluster sem CRDs do Argo Workflows ou IaC Stack. Em ambiente compartilhado, prefira [Kind do zero]({{< relref "/docs/getting-started/quickstart" >}}).

## 2. Instale o Argo e o controller

O Argo executa as etapas. Aguarde `deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

O [arquivo de valores](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-values.yaml) registra o alias `manual-lab`. Aguarde `deployed` novamente.

```bash
VERSION=v0.7.0
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## 3. Solicite uma ServiceAccount

Registre o [workflow e as permissões](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-manual.yaml). A [stack](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-stack.yaml) fixa a revisão do [módulo OpenTofu](https://github.com/iacstack/iac-stack-controller/blob/8066f4d95788f123340573ea6a6625a5b0f03921/website/static/examples/kind-lab/pvc-module/main.tf). Aguarde `Pending`.

```bash
kubectl create -f "$LAB/quickstart-manual.yaml"
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Confira a execução em espera. O último comando deve ficar sem saída.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

## 4. Revise e aprove {#review}

Guarde novos IDs a cada revisão. O plugin verifica o digest via Kubernetes.

```bash
WORKFLOW_UID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan hello-stack -n platform-system
```

Na criação espere `1 to add, 0 to change, 0 to destroy`. Confira `hello-stack`, `Hello from Kind` e montagem automática de token desativada. No plano de destroy espere apenas a remoção desta conta.

Confirme que os IDs continuam iguais. Aprove apenas esse plano em até uma hora. Se algum teste falhar, pare e refaça a revisão.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

Para recusar, troque apenas `approve` por `reject`. A rejeição do destroy preserva o recurso e o estado. Pare e mantenha o laboratório.


## 5. Verifique o recurso {#verified}

Espere `Verified` e `Hello from Kind false`. O exemplo usa a mesma mensagem do Kind. O estado fica no PVC `iacstack-kind-state`. O workflow usa um volume temporário separado.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
kubectl -n argo-workflows get pvc iacstack-kind-state
```

## 6. Solicite o destroy e limpe {#cleanup}

Com `Retain`, excluir apenas a stack preserva o recurso. Solicite a destruição no mesmo cluster e com o mesmo estado.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system patch iacstack hello-stack --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Repita a [revisão e aprovação](#review) com os **novos** IDs. Espere `0 to add, 0 to change, 1 to destroy`. Aprove apenas a remoção de `hello-stack`. Volte aqui logo após a decisão.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.reason}{"\n"}'
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

Prossiga apenas após `Destroyed`, `Verified` e ausência da ServiceAccount. Se houver falha ou dúvida, mantenha a stack, o PVC e as permissões. Confirme que os namespaces continuam exclusivos deste laboratório.

Salve as evidências necessárias. Remover os workflows concluídos desta stack libera os pods e seus logs antes de excluir o PVC.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.reason}')" = Destroyed:Verified
TARGET=$(kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found -o name)
test -z "$TARGET"
STACK_UID=$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl -n platform-system delete iacstack hello-stack
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-kind-state --timeout=2m
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
```

Remova apenas os namespaces criados aqui. Preserve o cluster e os CRDs compartilhados. Verifique discos retidos com o responsável pelo armazenamento. A cobrança pode continuar até a liberação.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl delete namespace iacstack-quickstart platform-system argo-workflows
kubectl get namespace iacstack-quickstart platform-system argo-workflows --ignore-not-found
```

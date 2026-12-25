---
title: Quickstart no Kind com aprovação manual
description: Revise o plano do OpenTofu e decida se ele pode criar um ConfigMap no seu computador.
weight: 10
---

Crie seu primeiro ConfigMap com aprovação manual. Você vai ver o plano, confirmar que o recurso ainda não existe e escolher **aprovar** ou **rejeitar**.

**Você precisa de** Docker em execução, Kind, kubectl, Helm 3+, Bash, jq e sha256sum. Use Linux ou WSL x86-64 com acesso à internet. O OpenTofu roda no cluster. Não precisa de AWS, Go nem plugin local.

> **Prévia local.** Este exemplo ainda precisa de homologação em um Kind limpo. Use só dados de teste. Quem pode ler o Workflow também pode ver o plano em texto.

## 1. Crie um cluster descartável

Cole os blocos em ordem no mesmo terminal. Pare se um comando falhar. Se já existir um cluster chamado `iacstack-manual`, preserve-o.

```bash
set -o pipefail
kind create cluster --name iacstack-manual --wait 2m
kubectl config current-context
```

Continue somente se o contexto for `kind-iacstack-manual`.

## 2. Instale o Argo e o IaC Stack

O Argo executa os passos. O controller acompanha a stack e registra sua decisão.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

O [arquivo de configuração](https://github.com/iacstack/iac-stack-controller/blob/053fbe2c266a00b5913a7e2275bf5579f0ccf103/website/static/examples/kind-lab/quickstart-values.yaml) registra o alias `manual-lab`. O [manifesto](https://github.com/iacstack/iac-stack-controller/blob/053fbe2c266a00b5913a7e2275bf5579f0ccf103/website/static/examples/kind-lab/quickstart-manual.yaml) instala as permissões e um único `WorkflowTemplate`. Ambos vêm da mesma revisão.

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/053fbe2c266a00b5913a7e2275bf5579f0ccf103/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.6.0 -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
kubectl create -f "$LAB/quickstart-manual.yaml"
```

## 3. Peça um ConfigMap

A stack seleciona `manual-lab` e passa a mensagem ao [módulo OpenTofu](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/website/static/examples/quickstart/module/main.tf). O runner v0.6.0 salva o plano em um volume temporário.

```bash
kubectl create -f - <<'YAML'
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: hello-stack
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: v0.6.0
  workflowRef:
    name: manual-lab
  inputs:
    message: Hello from Kind
  lifecycle:
    deletionPolicy: Retain
YAML
```

Aguarde a aprovação pendente. O último comando não deve imprimir nada, pois o ConfigMap ainda não foi criado.

```bash
kubectl -n platform-system wait iacstack/hello-stack \
  --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
kubectl -n iacstack-quickstart get configmap hello-stack --ignore-not-found
```

## 4. Revise o plano {#review}

Este bloco lê o plano do Workflow e confere seu SHA-256 com o valor registrado na stack. Mantenha a sessão aberta para decidir sobre esse mesmo plano.

```bash
stack_json() { kubectl -n platform-system get iacstack hello-stack -o json; }
unset REVIEWED
SNAPSHOT=$(stack_json) &&
GATE=$(jq -ec '.status.execution | select(.approvalState == "Pending")
  | .approval | select(.pending == true)' <<< "$SNAPSHOT") &&
WF=$(jq -er '.workflow' <<< "$GATE") &&
PLAN=$(kubectl -n argo-workflows get workflow "$WF" -o json |
  jq -er --argjson g "$GATE" 'select(.metadata.uid == $g.workflowUID)
    | .status.nodes[$g.artifactNodeID].outputs.artifacts[]
    | select(.name == $g.artifact) | .raw.data | select(length > 0)') &&
HASH=$(printf '%s' "$PLAN" | sha256sum | cut -d' ' -f1) &&
test "$HASH" = "$(jq -er '.preview.sha256' <<< "$GATE")" &&
REVIEWED="$SNAPSHOT" && printf '%s\n' "$PLAN"
```

Procure **`1 to add, 0 to change, 0 to destroy`**, o nome `hello-stack` e a mensagem `Hello from Kind`. Se o plano não aparecer ou mostrar outra mudança, pare.

## 5. Aprove ou rejeite

Escolha **uma** decisão em até uma hora. O comando cria uma `IaCStackApproval` vinculada à revisão do passo 4. O controller só libera a aplicação do plano aprovado.

```bash
read -rp 'Approve / Reject: ' DECISION
```

Digite `Approve` ou `Reject` e pressione Enter. Depois envie a decisão.

```bash
case "$DECISION" in
  Approve|Reject)
    test -n "${REVIEWED:-}" &&
    stack_json | jq -e --argjson old "$REVIEWED" --arg decision "$DECISION" '
      .status.execution.approval as $g
      | select(.metadata.uid == $old.metadata.uid and .metadata.generation == $old.metadata.generation
          and .status.execution.approvalState == "Pending" and $g == $old.status.execution.approval)
      | {apiVersion:"iacstack.io/v1alpha1", kind:"IaCStackApproval",
         metadata:{namespace:.metadata.namespace, name:$g.recordName},
         spec:{stack:.metadata.name, stackUID:.metadata.uid, workflowUID:$g.workflowUID,
               nodeID:$g.nodeID, planID:$g.planID, reviewDigest:$g.preview.sha256, decision:$decision}}' |
      kubectl create -f - ;;
  *) echo 'Use Approve or Reject' ;;
esac
```

Se a execução mudou, volte ao passo 4.

## 6. Confira o resultado

```bash
kubectl -n platform-system wait iacstack/hello-stack \
  --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl -n platform-system get iacstack hello-stack \
  -o jsonpath='{.status.execution.result}{" "}{.status.execution.reason}{" "}{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get configmap hello-stack --ignore-not-found \
  -o jsonpath='{.data.message}{"\n"}'
```

- **Approve** — procure `Verified` e a mensagem `Hello from Kind`.
- **Reject** — procure `ApprovalRejected`. O ConfigMap continua ausente.

### Se a execução parar

Confira a stack e os pods. Se um pod ficar em `Pending`, confira se há uma StorageClass padrão e se o volume de 1 Gi foi criado.

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n argo-workflows get pods,pvc
```

Com o [plugin opcional]({{< relref "/docs/reference/operator-cli" >}}), veja os passos e os logs sem abrir a interface do Argo.

```bash
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack artifacts hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step OpenTofu-Plan
```

## 7. Exclua o laboratório {#cleanup}

Exclua apenas o cluster criado no passo 1. Isso remove também o ConfigMap e o estado local do OpenTofu.

```bash
kind delete cluster --name iacstack-manual
```

Para explorar [apply direto]({{< relref "/docs/getting-started/quickstart-direct" >}}), [OPA ou drift]({{< relref "/docs/kind-labs" >}}), use o cluster separado desses exercícios.

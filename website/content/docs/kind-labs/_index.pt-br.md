---
title: Laboratórios no Kind
linkTitle: Labs no Kind
description: Crie ConfigMaps com aprovação, compare decisões do OPA e corrija drift em um cluster Kind local.
weight: 11
toc_hide: true
hide_summary: true
---

**Local · Sem AWS · Quickstart Kind concluído · Reserve 10–15 min por exercício.**

[Todos os laboratórios]({{< relref "/docs/labs" >}})


Faça estes exercícios no cluster descartável do [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}), onde o primeiro apply direto cria o ConfigMap `hello-stack`. Os recursos e o state ficam no Kubernetes. Não precisa de conta AWS, credenciais, bucket S3 nem EKS.

| Exercício | O que você vai observar |
| --- | --- |
| [Apply direto]({{< relref "/docs/getting-started/quickstart" >}}) | O runner valida, planeja e cria um ConfigMap sem aprovação. |
| [Aprovação manual](#1-aprovação-manual) | Uma pessoa revisa o plano salvo e decide se aplica. O OPA não participa. |
| [Governança com OPA](#2-governança-com-opa) | Rego permite um ConfigMap planejado e bloqueia outro. |
| [Drift](#3-altere-um-configmap-fora-do-workflow) | A próxima verificação periódica corrige uma alteração feita fora do fluxo. |

Use o chart v0.5.0 para o controller. Os templates de compatibilidade preservados ainda pinam o runner v0.4.0; eles exercitam workflows Continuous, não RunRequests individuais. Para instalar a versão atual e criar sua primeira stack, comece pelo [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}).

## Ordem recomendada de aprendizado

Após o bootstrap direto existente, priorize o exercício de aprovação manual e depois compare apply direto, OPA e drift. Estes templates de compatibilidade usam aprovação legada; o quickstart manual com aprovação gerenciada exige homologação separada. O sucesso de um ConfigMap local não comprova IAM no EKS, locking S3 ou permissões de artefatos.

## Prepare os exemplos de workflow

Tenha o Git instalado para baixar os exemplos da branch padrão (`main`).

Para os exercícios de aprovação e OPA, fique no diretório `quickstart` da instalação e mantenha o contexto `kind-iacstack-quickstart`. Você precisa de `jq` pra consultar o status do Argo e de uma StorageClass padrão pra provisionar o PVC de trabalho. Aguarde o fim do apply direto antes de atualizar o chart. O exercício de drift usa só o workflow direto e não depende dessa preparação.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart || {
  printf '%s\n' 'Selecione kind-iacstack-quickstart antes de continuar.' >&2
  exit 1
}
kubectl get storageclass
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.5.0
{{< lab-assets "consumer" >}}
{{< lab-assets "kind-lab" >}}
kubectl apply -k consumer
kubectl apply -f kind-lab/manual-workflow.yaml
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values kind-lab/controller-values.yaml --wait --timeout 4m
```

Abra os [values dos aliases]({{< site-asset "examples/kind-lab/controller-values.yaml" >}}), o [workflow manual]({{< site-asset "examples/kind-lab/manual-workflow.yaml" >}}) e o [workflow com OPA]({{< site-asset "examples/consumer/workflow.yaml" >}}). Os values preservam o alias `direct` e registram `manual-lab` e `governed-lab`. Os workflows reutilizam a ServiceAccount e as permissões limitadas a namespaces do quickstart. Os manifests de consumo adicionam permissão de claim só para as três stacks do exemplo. Não use esses values para sobrescrever outra instalação.


**Onde está a lógica?** Os dois workflows chamam os mesmos scripts de [plan]({{< site-asset "examples/consumer/scripts/plan.sh" >}}) e [apply]({{< site-asset "examples/consumer/scripts/apply.sh" >}}). O [Kustomize]({{< site-asset "examples/consumer/kustomization.yaml" >}}) coloca os scripts e a [regra Rego]({{< site-asset "examples/consumer/policies/policy.rego" >}}) em ConfigMaps distintos. Só o cenário com OPA lê a regra. Nos dois, revise o plano pelo log do Argo. Veja também [o mapa de arquivos do lab EKS]({{< relref "/docs/eks-labs" >}}#como-ler-os-arquivos-do-lab), que inclui os reports HTML opcionais.

## 1. Aprovação manual

A [stack manual]({{< site-asset "examples/kind-lab/manual.yaml" >}}) seleciona `manual-lab`. O Argo reutiliza as etapas de plan e apply publicadas, mas quem decide é uma pessoa depois de revisar o plano. O passo `inspect-plan` só verifica se há mudanças e não executa Rego. Se não houver mudanças numa reconciliação normal, o workflow informa `NoChanges` sem pedir aprovação.

```bash
kubectl apply -f kind-lab/manual.yaml
kubectl -n platform-system get iacstack consumer-manual -w
```

Quando a stack estiver aguardando aprovação, encerre a observação com Ctrl+C. O ConfigMap ainda não deve existir. Localize o Workflow e o nó de aprovação pendente:

```bash
kubectl -n iacstack-quickstart get configmap consumer-manual --ignore-not-found
WORKFLOW=$(kubectl -n platform-system get iacstack consumer-manual \
  -o jsonpath='{.status.execution.workflow}')
NODE_ID=$(kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq -er '.status.nodes | to_entries[] | select(.value.type == "Suspend" and .value.phase == "Running") | .key')
printf '%s\n' "$WORKFLOW" "$NODE_ID"
```

Na [interface do Argo]({{< relref "/docs/operations/argo-ui" >}}), abra o Workflow e leia os logs do nó `plan`. Com o servidor padrão do quickstart, também dá pra abrir os logs no terminal:

```bash
kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows logs "$WORKFLOW"
```

Escolha `Approve` só depois de confirmar que o plano cria o ConfigMap do lab. Pra testar a rejeição, troque `Approve` por `Reject` no bloco abaixo.

```bash
DECISION=Approve
test -n "$NODE_ID" && kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector "id=$NODE_ID,phase=Running" \
  --output-parameter "approval=$DECISION" --phase Succeeded
```

Aguarde o fim do workflow e confira o recurso e a stack:

```bash
kubectl -n platform-system get iacstack consumer-manual \
  -o jsonpath='{.status.result.outcome}{" "}{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get configmap consumer-manual --ignore-not-found \
  -o jsonpath='{.data.message}{"\n"}'
```

Se aprovar, o plano salvo é aplicado e o valor fica `Hello from manual`. Se rejeitar a primeira criação, a stack informa `ApprovalRejected` e o ConfigMap não existe. Para testar a decisão oposta, altere `spec.inputs.message` no `kind-lab/manual.yaml`, aplique novamente e procure pelo novo Workflow. Se rejeitar uma atualização, o valor anterior é preservado.

## 2. Governança com OPA

Os manifests [auto.yaml]({{< site-asset "examples/consumer/auto.yaml" >}}) e [deny.yaml]({{< site-asset "examples/consumer/deny.yaml" >}}) selecionam `governed-lab`. O nó `policy` avalia o `policy.rego` do exemplo com o resumo do plano. Os inputs de `policy_mode` são diferentes pra demonstrar dois resultados. Não é uma política de produção.

```bash
kubectl apply -f consumer/auto.yaml -f consumer/deny.yaml
kubectl -n platform-system get iacstack consumer-auto consumer-deny -w
```

Quando as duas tentativas terminarem, encerre a observação. Abra os Workflows correspondentes, pelo campo `status.execution.workflow` de cada stack, e confira a saída do nó `policy`. O esperado é `AutoApply` para `consumer-auto` e `Deny` para `consumer-deny`. Confira que só o ConfigMap permitido existe:

```bash
kubectl -n iacstack-quickstart get configmap consumer-auto \
  -o jsonpath='{.data.message}{"\n"}'
kubectl -n iacstack-quickstart get configmap consumer-deny --ignore-not-found
kubectl -n platform-system get iacstack consumer-deny \
  -o jsonpath='{.status.result.reason}{"\n"}'
```

O primeiro comando imprime `Hello from auto`. O segundo não imprime nada. O terceiro imprime `PolicyDenied`.

## 3. Altere um ConfigMap fora do workflow

Use o ConfigMap `hello-stack` do apply direto. Ative um intervalo curto de reconciliação e aguarde até a stack ficar pronta antes de alterar o ConfigMap. Não mude a mensagem na intenção da stack.

```bash
kubectl -n platform-system patch iacstack hello-stack --type=merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":"30s"}}}'
kubectl -n platform-system get iacstack hello-stack -w
```

Quando a stack estiver pronta, encerre a observação e faça uma alteração fora do workflow:

```bash
DESIRED_MESSAGE=$(kubectl -n platform-system get iacstack hello-stack \
  -o jsonpath='{.spec.inputs.message}')
printf '%s\n' "$DESIRED_MESSAGE"
kubectl -n iacstack-quickstart patch configmap hello-stack --type=merge \
  -p '{"data":{"message":"changed out of band"}}'
kubectl -n iacstack-quickstart get configmap hello-stack \
  -o jsonpath='{.data.message}{"\n"}' -w
```

Na próxima reconciliação periódica bem-sucedida, a mensagem volta ao valor de `DESIRED_MESSAGE`. Encerre a observação e verifique a execução da stack:

```bash
kubectl -n platform-system get iacstack hello-stack \
  -o jsonpath='{.status.execution.trigger}{" "}{.status.execution.workflow}{"\n"}'
```

Procure por `DriftCheck` e confira nos logs do Workflow o plano que corrigiu a alteração. O runner direto demonstra a correção sem uma política ou notificação de drift separada. Verificações posteriores podem informar que não há mudanças.

Trecho do teste automatizado em Kind: a alteração externa foi corrigida para o valor declarado no teste, sem editar a IaCStack. [Execução no GitHub Actions](https://github.com/iacstack/iac-stack-controller/actions/runs/46930491127/job/143637524707).

![O plano reverte a alteração externa e o apply atualiza um recurso]({{< site-asset "diagrams/kind-drift-evidence.pt-br.svg" >}})

## Limpe o laboratório

Quando terminar, exclua só o cluster descartável criado para o lab. Isso remove os ConfigMaps, o state do backend Kubernetes e os PVCs dos workflows. Não use essa limpeza em um cluster compartilhado.

```bash
kind delete cluster --name iacstack-quickstart
```

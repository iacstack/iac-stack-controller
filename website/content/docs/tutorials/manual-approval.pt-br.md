---
title: Workflow de aprovação manual
weight: 20
---

**Alternativa com a release:** [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}) inclui aprovação humana e política OPA no cluster do quickstart, sem builds locais. O exercício abaixo usa o harness de desenvolvimento.

Revise o plano salvo antes de alterar o alvo. O exercício usa o alias `iacstack` já instalado no Kind e um input que direciona o plano para aprovação humana. O desenho mostra esse caminho.

![Revisão, aprovação ou rejeição e autorização antes do apply]({{< site-asset "diagrams/workflow-manual.pt-br.svg" >}})

## 1. Envie um plano para revisão

Preserve o cluster de [Suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}). Baixe [manual-review.yaml]({{< site-asset "examples/kind/manual-review.yaml" >}}) e aplique o manifesto.

```bash
kubectl apply -f manual-review.yaml
kubectl -n platform-system get iacstack manual-review -w
```

## 2. Inspecione o plano e o nó de aprovação

Quando o workflow chegar ao nó de suspensão, consulte o resumo do plano e o identificador do nó. No Argo, o nó de plan também guarda o artefato detalhado para revisão.

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack manual-review \
  -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq '.status.outputs.parameters // [] | map(select(.name == "plan-summary"))'
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq '.status.nodes | to_entries[] | select(.value.type == "Suspend" and .value.phase == "Running") | .key'
```

Confirme que o alvo ainda está ausente com `kubectl -n e2e-target get cm manual-review --ignore-not-found`.

[Veja como abrir a UI e inspecionar o nó de plano]({{< relref "/docs/operations/argo-ui" >}})

## 3. Decida e confira o resultado

Preencha o ID do nó em execução e escolha `Approve` ou `Reject`. O comando abaixo executa a CLI dentro do servidor Argo deste laboratório descartável.

```bash
NODE_ID="paste-node-id-here"
DECISION=Approve
kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector "id=$NODE_ID,phase=Running" \
  --output-parameter "approval=$DECISION" --phase Succeeded
```


```bash
kubectl -n platform-system get iacstack manual-review -o json | jq '.status'
kubectl -n e2e-target get configmap manual-review --ignore-not-found
```

Se aprovar, o workflow solicita a autorização do controller, confirma o claim e aplica o plano revisado. Se rejeitar, o alvo permanece como estava e a stack registra a decisão. Para testar a outra escolha, envie um novo input e consulte o novo workflow e o novo ID do nó.

```bash
kubectl -n platform-system patch iacstack manual-review --type=merge \
  -p '{"spec":{"inputs":{"cidr":"10.83.0.0/16"}}}'
```

[Contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) · [Workflow com governança OPA]({{< relref "/docs/tutorials/opa-governance" >}})

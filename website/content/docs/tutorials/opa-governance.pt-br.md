---
title: Workflow com governança OPA
weight: 30
---

**Alternativa com a release:** [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}) inclui aprovação humana e política OPA no cluster do quickstart, sem builds locais. O exercício abaixo usa o harness de desenvolvimento.

Use política para decidir o que acontece depois do plan. O controller coordena a tentativa. O workflow avalia o OPA, pausa para revisão quando necessário e obtém autorização antes do apply.

![Decisão do OPA e execução]({{< site-asset "diagrams/execute-selected-workflow.svg" >}})

## 1. Execute o cenário governado

Instale os pré-requisitos de [Suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}) e execute o cenário a partir da raiz do repositório.

```bash
python tests/e2e/run.py --engine tofu --scenario governed --keep-cluster
```

O harness cria um novo cluster Kind, verifica cada resultado e imprime o kubeconfig. Use `--engine terraform` para repetir com Terraform.

## 2. Compare as decisões de política

| Input ou evento | Decisão no lab | Resultado no alvo |
| --- | --- | --- |
| Criar com o baseline `10.81.0.0/16` | `AutoApply` | O ConfigMap é criado depois do claim. |
| Alterar para `10.82.0.0/16` | `RequireApproval` | O alvo preserva o valor anterior enquanto aguarda revisão. |
| Solicitar `192.168.0.0/16` | `Deny` | A tentativa reporta `PolicyDenied` e preserva o alvo. |

## 3. Observe dois tipos de correção de drift

O harness edita o ConfigMap fora da stack e aguarda a checagem agendada. Para o input de baseline, a política permite correção automática. Para o input que passou por revisão, a política aguarda aprovação humana antes de restaurar o valor declarado. Inspecione os workflows correspondentes e o status da stack.

```bash
kubectl -n platform-system get iacstack opa -o yaml
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=opa
kubectl -n e2e-target get configmap opa \
  -o jsonpath='{.data.network\.json}'
```

Para decidir uma aprovação manualmente, use o [workflow de aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}}). Siga a limpeza do Kind em [Suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}).

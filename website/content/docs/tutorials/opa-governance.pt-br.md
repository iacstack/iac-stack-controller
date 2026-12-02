---
title: Workflow com governança OPA
weight: 30
---

Use o cluster isolado da [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}). Em [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}), execute apenas a seção de instalação. Ela baixa os manifestos e registra o alias governed-lab. É necessário ter uma StorageClass dinâmica padrão. Mantenha o mesmo contexto e diretório.

Se você já concluiu o tutorial manual, reuse a evidência daquela decisão e execute apenas os manifestos auto e deny abaixo. Uma stack já reconciliada pode retornar NoChanges.

## Execute as três decisões da política

Use stacks consumer novas para observar os resultados de primeira criação. A política da release lê o modo, o código de saída do plan, a operação e a contagem de exclusões.

```bash
kubectl apply -f consumer-auto.yaml -f consumer-manual.yaml -f consumer-deny.yaml
kubectl -n platform-system get iacstack -w
```

| Stack | Decisão | Alvo esperado |
|---|---|---|
| consumer-auto | AutoApply | ConfigMap criado após autorização e claim. |
| consumer-manual | RequireApproval | Aguarda no gate. Siga [Apply com aprovação]({{< relref "/docs/tutorials/manual-approval" >}}). |
| consumer-deny | Deny | Blocked / PolicyDenied. Apply pulado e alvo ausente. |

Quando a tentativa negada terminar, compare a fase do workflow, o resultado da stack e o alvo, nessa ordem.

```bash
WF=$(kubectl -n platform-system get iacstack consumer-deny -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF" -o jsonpath='{.status.phase}{"\n"}'
kubectl -n platform-system get iacstack consumer-deny -o json | jq '.status'
kubectl -n iacstack-quickstart get cm consumer-deny --ignore-not-found
kubectl -n iacstack-quickstart get cm consumer-auto
```

## O que o OPA decidiu nos planos reais da AWS

O template EKS avaliou mudanças de recursos AWS. A tabela traz os resultados registrados no laboratório. Os comandos acima atuam sobre ConfigMaps.

| Plano | Decisão | Verificação |
|---|---|---|
| S3 privado | AutoApply | Verified. Os quatro bloqueios de acesso público habilitados. |
| S3 público | Deny | Argo Succeeded. IaCStack Blocked / PolicyDenied. Apply pulado. HeadBucket retornou 404. |
| VPC | RequireApproval | Verified / ManualApproval. A EC2 confirmou a VPC após a aprovação. |

![Relatório de governança mostrando a decisão Deny]({{< site-asset "images/tutorials/opa-s3-deny.png" >}})

Um workflow pode terminar com sucesso ao cumprir uma negativa. Consulte o resultado da stack para saber se a mudança foi aplicada. Em verificações DriftCheck posteriores, a tag Name da VPC foi restaurada automaticamente e o DNS hostnames foi restaurado após aprovação.

[Suíte de regressão em Kind]({{< relref "/docs/operations/kind-test-suite" >}}) · [Limpeza e propriedade do state]({{< relref "/docs/operations/helm-lifecycle" >}})

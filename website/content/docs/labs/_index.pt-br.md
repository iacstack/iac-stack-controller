---
title: Laboratórios
description: Escolha um lab local sem conta de nuvem ou rode Terraform na AWS em um EKS de sandbox existente.
weight: 10
---

Escolha primeiro o ambiente e depois o que quer observar. As duas trilhas são independentes. Se é seu primeiro contato com o controller, comece no Kind.

| Ambiente | O que você precisa | Primeiro resultado |
| --- | --- | --- |
| [Kind: sem AWS]({{< relref "/docs/kind-labs" >}}) | Runtime de containers, Kind, kubectl e Helm. As imagens da release são Linux/amd64. | Crie um ConfigMap, altere um input e veja o controller reconciliar a mudança. |
| [EKS: Terraform na AWS]({{< relref "/docs/eks-labs" >}}) | EKS de sandbox já criado, identidade para os pods e um bucket S3 privado. O guia de preparação lista os acessos. | Crie um Security Group e confirme pela AWS CLI. |

## Escolha o fluxo que quer testar

| Quero ver… | Kind | EKS |
| --- | --- | --- |
| Aplicar uma mudança sem parar | [Apply direto]({{< relref "/docs/getting-started/quickstart" >}}) | [Validate, Plan, Apply]({{< relref "/docs/eks-labs/direct-apply" >}}) |
| Revisar antes de aplicar | [Pausar, aprovar ou rejeitar]({{< relref "/docs/kind-labs" >}}#1-aprovação-manual) | [Revisar o HTML e aprovar ou rejeitar]({{< relref "/docs/eks-labs/manual-approval" >}}) |
| Deixar a política decidir | [Comparar permissão e bloqueio]({{< relref "/docs/kind-labs" >}}#2-governança-com-opa) | [Comparar apply automático, bloqueio e revisão manual]({{< relref "/docs/eks-labs/opa-governance" >}}) |
| Corrigir uma mudança fora da pipeline | [Alterar um ConfigMap e ver a correção]({{< relref "/docs/kind-labs" >}}#3-altere-um-configmap-fora-do-workflow) | [Observar drift com governança]({{< relref "/docs/eks-labs/opa-governance" >}}) |

Depois de uma execução local, você pode [acrescentar uma etapa ao seu workflow]({{< relref "/docs/tutorials/create-workflow" >}}) ou [entregar a stack a partir do Git]({{< relref "/docs/tutorials/sync-from-git" >}}). São extensões opcionais, não pré-requisitos.

{{< alpha-guide "labs/composable" >}}

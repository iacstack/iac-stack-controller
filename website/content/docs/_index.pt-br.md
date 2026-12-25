---
title: Documentação
type: docs
weight: 1
---

O IaC Stack coordena mudanças de infraestrutura a partir de intenções na API do Kubernetes. O Argo executa o workflow, que mantém suas ferramentas, identidades e regras.

## Comece aqui

[Entenda o IaC Stack]({{< relref "/docs/what-is-iacstack" >}}) e veja se atende ao que você precisa. Quando quiser testar:

**[Crie sua primeira stack no Kubernetes]({{< relref "/docs/getting-started" >}})**

[Avalie os requisitos de adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}}).

## Arquiteturas de referência

[Explore oito arquiteturas de referência]({{< relref "/docs/reference-architectures" >}}): topologias de plataforma, provisionamento governado, Day 2, autosserviço e workflows orientados a eventos.

## Operação e CLI

[Diagnostique uma stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) ou consulte o [ciclo de vida do Helm]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Referência técnica

[Veja a API e o contrato]({{< relref "/docs/reference" >}}) antes de integrar um workflow ou configurar acesso.

## Trilhas práticas

- [Aprovação manual no EKS]({{< relref "/docs/eks-labs/manual-approval" >}}): conheça o fluxo de revisão antes do apply. Consulte os pré-requisitos e as limitações do laboratório.
- [Kind sem AWS]({{< relref "/docs/getting-started/quickstart" >}}): prepare um ambiente local e explore os cenários disponíveis.
- [CLI de execução]({{< relref "/docs/reference/execution-cli" >}}): acompanhe status, etapas, logs e aprovações.
- [Execuções sob demanda]({{< relref "/docs/reference/run-requests" >}}) e [gatilhos de reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): entenda operações Day 2.

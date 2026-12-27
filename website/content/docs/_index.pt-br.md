---
title: Documentação
type: docs
weight: 1
---

O IaC Stack coordena provisionamento e operações de infraestrutura por meio de intenções na API do Kubernetes. O motor de workflow (Argo Workflows ou Tekton Pipelines) executa a automação, mantendo suas ferramentas, identidades e regras.

## Comece aqui

**Novo no IaC Stack?** Comece pelos [seis Quickstarts]({{< relref "/docs/getting-started" >}}). Escolha Argo ou Tekton e um ambiente: Kind local, Kubernetes existente ou AWS EKS. Você vai instalar, registrar uma automação, declarar uma stack, aprovar o plano e validar o resultado.

[Avalie os requisitos de adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}}).

## Arquiteturas de referência

[Explore oito arquiteturas de referência]({{< relref "/docs/reference-architectures" >}}): topologias de plataforma, provisionamento governado, Day 2, autosserviço e workflows orientados a eventos.

## Operação e CLI

[Diagnostique uma stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) ou consulte o [ciclo de vida do Helm]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Referência técnica

[Veja a API e o contrato]({{< relref "/docs/reference" >}}) antes de integrar um workflow ou configurar acesso.

## Trilhas práticas

- [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}): acompanhe status, etapas, logs e aprovações.
- [Execuções sob demanda]({{< relref "/docs/reference/run-requests" >}}) e [gatilhos de reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): entenda operações Day 2.

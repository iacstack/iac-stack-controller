---
title: Documentação
type: docs
weight: 1
---

O IaC Stack coordena mudanças de infraestrutura a partir de intenções na API do Kubernetes. O Argo executa o workflow, que mantém suas ferramentas, identidades e regras.

## Comece aqui

Escolha um ambiente e siga o mesmo guia até a limpeza. As duas prévias usam aprovação manual gerenciada e aguardam homologação em ambiente limpo. Revise o plano em texto no terminal e decida se o workflow pode prosseguir.

- **[Quickstart Kind · sem AWS]({{< relref "/docs/getting-started/quickstart" >}})** — crie um ConfigMap com OpenTofu em um cluster local descartável. Basta o kubectl para revisar e decidir.
- **[Quickstart EKS · AWS]({{< relref "/docs/eks-labs" >}})** — crie um Security Group com Terraform em um EKS existente. Use uma conta AWS descartável, com permissões amplas para o runner, o plugin e acesso HTTPS ao Argo Server. Há custos de AWS.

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

---
title: Documentação
type: docs
weight: 1
---

O IaC Stack coordena mudanças de infraestrutura a partir de intenções na API do Kubernetes. O Argo executa o workflow, que mantém suas ferramentas, identidades e regras.

## Comece aqui

Escolha um guia e siga até a limpeza. Use [o plugin]({{< relref "/docs/getting-started/install-cli" >}}) para revisar o plano e aprovar ou rejeitar a mudança. Aguarde a homologação e publicação dos pacotes da v0.7.0.

1. **[Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — Crie uma ServiceAccount com OpenTofu em um cluster de testes que você já tem.
2. **[Kind do zero]({{< relref "/docs/getting-started/quickstart" >}})** — Crie um cluster local descartável e a mesma ServiceAccount, sem conta AWS.
3. **[EKS em sandbox]({{< relref "/docs/eks-labs" >}})** — Crie um Security Group com Terraform e Pod Identity. Use uma conta AWS descartável. A política EC2 restrita aguarda validação no EKS. Há custos.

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

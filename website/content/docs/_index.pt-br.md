---
title: Documentação
type: docs
weight: 1
---

O IaC Stack coordena mudanças de infraestrutura a partir de intenções na API do Kubernetes. O Argo executa o workflow, que mantém suas ferramentas, identidades e regras.

## Comece aqui

Escolha um guia e siga até a limpeza. Use [o plugin]({{< relref "/docs/getting-started/install-cli" >}}) para revisar o plano e aprovar ou rejeitar a mudança. Use o plugin, o chart e o runner da v0.8.0 juntos.

| Ambiente | Argo Workflows | Tekton experimental |
| --- | --- | --- |
| Kind · PVC | [Criar ServiceAccount]({{< relref "/docs/getting-started/quickstart" >}}) | [Criar ServiceAccount]({{< relref "/docs/getting-started/tekton-kind" >}}) |
| Kubernetes · StorageClass | [Criar ServiceAccount]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Criar ServiceAccount]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) |
| EKS · S3 | [Criar Security Group]({{< relref "/docs/eks-labs/s3" >}}) | [Criar Security Group]({{< relref "/docs/getting-started/tekton-eks" >}}) |

Comece pelo Kind para testar sem AWS. No Kubernetes, escolha uma classe de armazenamento disponível. Os dois roteiros usam OpenTofu. No EKS, o Terraform cria um Security Group sem regras. O S3 guarda o estado e, no Argo, os artefatos privados. Use uma conta de laboratório. Há custos de AWS.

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

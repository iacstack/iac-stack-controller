---
title: Documentação
type: docs
weight: 1
---

**Primeira execução de Terraform na AWS:** [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs" >}}) → [1. Apply direto de Security Group]({{< relref "/docs/eks-labs/direct-apply" >}}) → [2. Apply com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}) → [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}}).

O IaC Stack Controller gerencia infraestrutura declarada como recursos `IaCStack` no Kubernetes. O Argo Workflows orquestra a pipeline selecionada por cada stack.

## Sua jornada de aprendizado

1. Entenda o produto e seus limites.
2. Instale e reconcilie sua primeira stack.
3. Explore aplicação direta, aprovação e governança.
4. [Crie seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) e [construa um runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}).
5. [Adote uma pipeline existente]({{< relref "/docs/tutorials/bring-your-own" >}}) usando a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}).

## Explore a documentação

- [O que é o IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) apresenta o produto e o papel do controller.
- [Primeiros passos]({{< relref "/docs/getting-started" >}}) explica como instalar e executar a primeira stack.
- [Conceitos]({{< relref "/docs/concepts" >}}) explica por que usar o controller e onde o GitOps entra.
- [Como funciona]({{< relref "/docs/how-it-works" >}}) acompanha a intenção da declaração até a reconciliação.
- [Tutoriais]({{< relref "/docs/tutorials" >}}) apresenta três cenários principais e guias complementares de integração.
- [Arquitetura]({{< relref "/docs/architecture" >}}) explica as responsabilidades do controller, do adapter e do runner.
- [Operação]({{< relref "/docs/operations" >}}) cobre ciclo de vida, state e diagnóstico.
- [Referência]({{< relref "/docs/reference" >}}) reúne os links da API e do contrato de execução.

## Plataforma e autores de workflows

[Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Integração com Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}}) · [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Migre GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) · [Workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}) · [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}})

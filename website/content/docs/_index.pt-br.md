---
title: Documentação
type: docs
weight: 1
---

O IaC Stack Controller acompanha o ciclo de vida das stacks declaradas no Kubernetes. Cada `IaCStack` seleciona o workflow que o Argo executa.

## Por onde começar

- **Primeiro contato?** [Comece no Kind]({{< relref "/docs/getting-started/quickstart" >}}). Use um cluster local para ver apply direto, aprovação, OPA e drift em ConfigMaps. Não precisa de conta AWS.
- **Já tem um EKS de sandbox?** [Abra os labs no EKS]({{< relref "/docs/eks-labs" >}}). Use um cluster existente para executar Terraform com Pod Identity e S3 e conferir o resultado na AWS.
- **Quer só instalar em um Kubernetes existente?** Siga a [instalação com Helm]({{< relref "/docs/getting-started/helm" >}}).

## Explore a documentação

- [O que é o IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) apresenta o produto e o papel do controller.
- [Primeiros passos]({{< relref "/docs/getting-started" >}}) explica como instalar e executar a primeira stack.
- [Conceitos]({{< relref "/docs/concepts" >}}) explica por que usar o controller e onde o GitOps entra.
- [Como funciona]({{< relref "/docs/how-it-works" >}}) acompanha a intenção da declaração até a reconciliação.
- [Tutoriais]({{< relref "/docs/tutorials" >}}) reúne exemplos avançados, integrações e personalização de workflows.
- [Arquitetura]({{< relref "/docs/architecture" >}}) explica as responsabilidades do controller, do adapter e do runner.
- [Operação]({{< relref "/docs/operations" >}}) cobre ciclo de vida, state e diagnóstico.
- [Referência]({{< relref "/docs/reference" >}}) reúne os links da API e do contrato de execução.

## Plataforma e autores de workflows

[Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Integração com Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}}) · [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Migre GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) · [Workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}) · [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}})

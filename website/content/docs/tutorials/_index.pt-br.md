---
title: Tutoriais de workflows
description: Explore cinco pipelines, da aplicação direta à revisão de política, segurança e custo.
weight: 40
---

Comece pelo quickstart Helm. Apply direto, aprovação manual e OPA usam IaCStack e alias registrado. Checkov e Infracost são labs plan-only com steps de análise Argo reutilizáveis; nenhum exige conta AWS nem cria recursos cloud.

- [Aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}})
- [Aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}})
- [Governança com OPA]({{< relref "/docs/tutorials/opa-governance" >}})
- [Revisão de segurança com Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}})
- [Revisão de custos com Infracost]({{< relref "/docs/tutorials/infracost-review" >}})

Comece pela aplicação direta no Kind. Use [exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}) para um laboratório multi-step de OPA/aprovação com runners e chart da release, sem o harness de desenvolvimento. Os exercícios originais de aprovação e OPA no harness continuam disponíveis para testes aprofundados. Checkov e Infracost oferecem exercícios plan-only e templates reutilizáveis.

[Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

## Construa sua integração

- [Crie seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) — registre um novo alias e execute outra stack.
- [Construa uma imagem de runner personalizada]({{< relref "/docs/tutorials/custom-runner" >}}) — adicione ferramentas ou use sua imagem base.
- [Referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}) — comandos, transporte e autorização.

## Guias de release e integração

- [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}})
- [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}})
- [Migre uma pipeline GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}})
- [Workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}})

## Onde executar os exemplos

Os mesmos tutoriais IaCStack/Argo se aplicam conceitualmente a um sandbox Kubernetes existente usando [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}). Kind é o caminho local reproduzível, não dependência. Veja [Exemplo de integração EKS]({{< relref "/docs/getting-started/eks" >}}) para requisitos AWS. O aceite prático entre distribuições está pendente.

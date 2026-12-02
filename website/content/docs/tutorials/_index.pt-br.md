---
title: Tutoriais de workflows
description: Escolha entre apply direto, aprovação manual e governança com OPA.
weight: 40
---

[Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}) → escolha como uma mudança chega ao apply.

## Três cenários principais

1. **[Apply direto]({{< relref "/docs/tutorials/direct-apply" >}})** — aplique uma atualização de ConfigMap automaticamente e confira o valor.
2. **[Apply com aprovação]({{< relref "/docs/tutorials/manual-approval" >}})** — revise o plano salvo e aprove ou rejeite antes da alteração do alvo.
3. **[Governança com OPA]({{< relref "/docs/tutorials/opa-governance" >}})** — deixe a política escolher entre aplicação automática, revisão humana e bloqueio.

## Tutoriais extras

Laboratórios de análise do plano · [Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}}) · [Infracost]({{< relref "/docs/tutorials/infracost-review" >}})

[Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

### Construa sua integração

- [Crie seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) — registre um novo alias e execute outra stack.
- [Construa uma imagem de runner personalizada]({{< relref "/docs/tutorials/custom-runner" >}}) — adicione ferramentas ou use sua imagem base.
- [Referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}) — comandos, transporte e autorização.

### Guias de release e integração

- [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}})
- [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}})
- [Migre uma pipeline GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}})
- [Workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}})

[Pré-requisitos no EKS]({{< relref "/docs/getting-started/eks" >}}) · [Suíte de regressão em Kind]({{< relref "/docs/operations/kind-test-suite" >}})

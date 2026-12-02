---
title: Guias de integração e customização
linkTitle: Guias
description: Guias de integração, runners, revisão de segurança e custo.
weight: 30
---

Se você ainda não rodou a primeira stack, [comece pelo Kind]({{< relref "/docs/getting-started/quickstart" >}}). Volte aqui quando quiser adaptar a pipeline, conectar o Git ou preparar uma adoção.

| Quero… | Guia |
| --- | --- |
| **Modificar um workflow e ver a mudança no Argo** | [Acrescente uma etapa ao workflow do Kind]({{< relref "/docs/tutorials/create-workflow" >}}) |
| **Entregar a declaração via GitOps** | [Sincronize uma IaCStack no Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}) |
| **Reaproveitar uma pipeline existente** | [Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) ou [migre um pipeline do GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) |
| **Criar uma pipeline com várias etapas** | [Monte o WorkflowTemplate]({{< relref "/docs/tutorials/build-pipeline" >}}) e [transporte o plano entre pods]({{< relref "/docs/tutorials/workspace-artifacts" >}}) |
| **Usar minhas ferramentas e minha imagem** | [Crie um runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) |
| **Ajustar a revisão no Argo** | [Personalize formulários, labels e relatórios]({{< relref "/docs/argo-customization" >}}) |
| **Entender a interface com o controller** | [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) e [referência da CLI]({{< relref "/docs/reference/execution-cli" >}}) |

## Pratique uma tarefa específica

- [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}): teste os resultados do workflow governado com artefatos de release.
- [Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}}) e [Infracost]({{< relref "/docs/tutorials/infracost-review" >}}): experimente análise de segurança e custo do plano sem executar apply.
- [Suíte de regressão em Kind]({{< relref "/docs/operations/kind-test-suite" >}}): valide o produto a partir do código-fonte.

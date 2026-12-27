---
title: Argo Workflows
description: Configure o workflow que planeja, revisa e aplica mudanças na stack.
weight: 10
---

Argo Workflows é o motor de execução padrão. O controller entrega a intenção da stack, e sua equipe define a pipeline que vai rodar, incluindo imagens, etapas, credenciais e pontos de decisão.

## Workflow, WorkflowTemplate e alias

| Termo | O que significa |
| --- | --- |
| `WorkflowTemplate` | A definição reutilizável da pipeline no Kubernetes. Descreve o ponto de entrada, os inputs e os passos ou tarefas de um DAG. |
| `Workflow` | Uma execução dessa pipeline. É o recurso que você inspeciona no Argo para acompanhar etapas, aprovações, outputs e falhas. |
| Alias | O nome registrado que a stack escolhe com `spec.workflowRef.name`. A configuração do controller associa esse nome ao template, namespace, ServiceAccount e contrato de execução. |

O exemplo abaixo mostra o ponto de entrada e a passagem da intenção no template de aplicação direta. O YAML declara o runner e as permissões do laboratório. O script do runner fica em um arquivo separado.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: iacstack-quickstart-direct
  namespace: argo-workflows
spec:
  entrypoint: direct
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
```

O parâmetro `intent` carrega a solicitação da stack. O runner lê a intenção com `iacstack intent read`, resolve a revisão Git e o vínculo com o state e reporta o resultado. O template disponibiliza esses outputs ao adapter para o controller registrar o desfecho. O fixture disponível para download usa uma tag local do runner; o [quickstart com Helm]({{< relref "/docs/getting-started" >}}) substitui essa referência pela imagem versionada no GHCR. [Manifesto completo do workflow]({{< site-asset "examples/quickstart/workflow.yaml" >}}) · [script do nó direto]({{< site-asset "examples/quickstart/scripts/validate-plan-apply.sh" >}})

## Configure sua própria pipeline

1. **Defina como executar.** Use `steps` para etapas sequenciais ou um `dag` para dependências explícitas. Escolha as imagens de validate, plan, política, revisão e apply. O laboratório direto usa um único runner. Uma pipeline governada pode dividir o trabalho em etapas independentes e transportar o mesmo plano salvo entre elas.
2. **Crie a identidade de execução.** Dê à ServiceAccount as permissões para publicar os resultados das tarefas do Argo e acessar o destino e o state. Limite o runner e as permissões ao workflow.
3. **Cadastre a integração.** Informe alias, WorkflowTemplate, namespace, ServiceAccount e parâmetros do contrato no controller. Configure o modo de autorização e selecione o alias na stack.
4. **Publique o resultado.** Informe a fonte resolvida, o vínculo com o alvo, o progresso observado e o desfecho. Quando a autorização estiver habilitada, o workflow solicita e registra o claim antes de aplicar. Uma aprovação humana pode ser modelada como uma etapa de suspensão no Argo.

Depois de aplicar os manifests do exemplo de instalação no Kubernetes, consulte o template e suas execuções. Ajuste os nomes e namespaces para sua instalação:

```bash
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
```

Use [Primeiros passos]({{< relref "/docs/getting-started" >}}) para rodar o fluxo direto. Os [tutoriais de workflows]({{< relref "/docs/tutorials" >}}) cobrem aprovação, OPA, Checkov e Infracost. O [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) define os sinais para uma integração própria.

[WorkflowTemplates no Argo](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/)

Próximos passos: [crie e registre seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}), [construa uma imagem de runner]({{< relref "/docs/tutorials/custom-runner" >}}) ou [aprenda os comandos da CLI]({{< relref "/docs/reference/execution-cli" >}}).

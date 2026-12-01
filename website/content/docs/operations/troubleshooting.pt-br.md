---
title: Troubleshooting
description: Investigue uma IaCStack do status do recurso até a etapa que falhou no Argo.
weight: 5
---

Comece pela stack afetada. O status mostra o que o controller observou, e o Workflow e seus Pods mostram onde a pipeline parou. Os comandos abaixo usam os namespaces do [quickstart]({{< relref "/docs/getting-started" >}}). Substitua os valores pelos do seu ambiente.

## 1. Confira o recurso e seus eventos

```bash
STACK_NS=platform-system
STACK=hello-stack
WORKFLOW_NS=argo-workflows

kubectl config current-context
kubectl -n "$STACK_NS" get iacstack "$STACK" -o yaml
kubectl -n "$STACK_NS" describe iacstack "$STACK"
kubectl -n "$STACK_NS" get events \
  --field-selector "involvedObject.kind=IaCStack,involvedObject.name=$STACK" \
  --sort-by=.metadata.creationTimestamp
```

Na `spec`, confira o repositório, caminho e versão em `sourceRef`, os inputs, o alias em `workflowRef.name`, as dependências e se `suspend` está habilitado. Se o alias foi omitido, confira o default na configuração do controller.

No `status`, compare `observedGeneration` com `metadata.generation`. Se forem diferentes, o status pode refletir uma configuração anterior. Se forem iguais, ainda é preciso ler as condições e a fase. Compare a revisão pedida em `spec.sourceRef.version` com a resolução registrada para a tentativa quando disponível.

| Campo | Como interpretar |
| --- | --- |
| `status.conditions` | Veja `type`, `status`, `reason` e `message`. A condição explica o que o controller registrou para aquela geração. |
| `status.execution` | Identifica a tentativa registrada pelo alias, nome do Workflow, fase e `intentHash`. Confira `scheduledAt` e `finishedAt` quando presentes. |
| `status.execution.resolvedSource` | Mostra a revisão e o vínculo com o alvo que o executor reportou para essa tentativa. |
| `status.lastCheckTime`, `lastSuccessTime`, `driftPending` | Ajudam a distinguir a última verificação, o último resultado pronto e drift ainda pendente. |

## 2. Siga o nome do Workflow até a etapa que parou

```bash
WORKFLOW=$(kubectl -n "$STACK_NS" get iacstack "$STACK" \
  -o jsonpath='{.status.execution.workflow}')
printf '%s\n' "$WORKFLOW"
```

Se o nome estiver vazio, vá para os logs do controller. Se houver um nome, use o namespace da integração selecionada. Para descobrir o namespace de uma tentativa já registrada, consulte `status.execution.integration.namespace` ou a configuração do alias.

```bash
kubectl -n "$WORKFLOW_NS" get workflow "$WORKFLOW" -o yaml
kubectl -n "$WORKFLOW_NS" describe workflow "$WORKFLOW"
kubectl -n "$WORKFLOW_NS" get pods \
  -l "workflows.argoproj.io/workflow=$WORKFLOW" -o wide
```

Identifique o primeiro nó com erro ou em espera na [UI do Argo]({{< relref "/docs/operations/argo-ui" >}}) ou em `status.nodes` do Workflow, quando disponível. Se houver um Pod associado, coloque o nome dele em `POD` e execute os comandos abaixo. Consulte `init` ou `wait` se existirem e o erro ocorreu no download ou envio de artefatos. Para um contêiner reiniciado, use `kubectl logs` com `--previous`.

```bash
kubectl -n "$WORKFLOW_NS" describe pod "$POD"
kubectl -n "$WORKFLOW_NS" logs "$POD" -c main --timestamps
```

## 3. Correlacione os logs do controller

A `IaCStack` é um recurso da API Kubernetes. Procure as decisões de reconciliação nos logs do Deployment do controller e a execução do Terraform ou OpenTofu nos Pods da pipeline.

```bash
CONTROLLER_NS=platform-system

kubectl -n "$CONTROLLER_NS" logs -l app=iacstack-controller \
  -c controller --prefix=true --since=30m
```

O seletor consulta as réplicas do controller. Use os campos JSON `namespace`, `stack`, `workflow` ou `intentHash` quando estiverem presentes para filtrar a tentativa. Se a stack foi recriada com o mesmo nome, compare também o `uid`. Quando disponível no agregador de logs, use a janela da tentativa, do agendamento ao término.

## 4. Identifique o próximo ponto de diagnóstico

| Sintoma | O que conferir |
| --- | --- |
| Nenhum Workflow foi criado | Leia a condição e os eventos. `UnknownWorkflow` indica problema no alias registrado. Confira também dependências, suspensão, existência do WorkflowTemplate no namespace correto e permissões do controller. |
| Workflow existe, mas sem Pod ativo | Abra os nós. Um `Suspend` em execução pode estar aguardando uma decisão. Se a etapa deveria iniciar um Pod, inspecione os eventos do Workflow e as permissões da ServiceAccount no Argo. |
| Pod em `Pending` ou `ImagePullBackOff` | Leia os eventos do Pod para distinguir agendamento, referência da imagem e acesso ao registry. Para imagens de release, confira a tag, o acesso ao registry e a arquitetura dos nodes (Linux/amd64 na release inicial). Apenas para imagens de desenvolvimento locais, confirme que a imagem foi carregada no cluster Kind correto. |
| Workflow terminou, mas a stack está bloqueada | Confira a fase e os motivos na stack. Para `InvalidExecutionContract`, confira os nomes dos parâmetros globais e os outputs reportados pelo executor. Leia a decisão do OPA ou da aprovação no próprio Workflow. |
| `ExecutionMissing` | Confirme se Pods e processos de execução terminaram e confira o backend e o lock do state antes de solicitar retry. |
| Drift pendente | Abra o Workflow que reportou o drift, confira o plano e a política de execução. Depois da remediação, confirme a convergência pelo próximo resultado pronto e por `status.driftPending`. |

Ao reportar um problema, inclua a revisão do código, as versões de Kubernetes e Argo e o resultado esperado e observado. Remova credenciais, identificadores privados e dados sensíveis dos manifests, planos e logs compartilhados.

[Observabilidade]({{< relref "/docs/operations/observability" >}}) · [API da IaCStack]({{< relref "/docs/reference/iacstack-api" >}}) · [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}})

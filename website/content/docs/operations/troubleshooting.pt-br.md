---
title: Diagnóstico e solução de problemas
description: Investigue uma tentativa do status da stack até as tarefas do Argo ou Tekton.
weight: 5
---

[Controller v0.9.0 · Pedido bloqueado ou resposta perdida]({{< relref "/docs/platform-090/composition" >}})

Comece pela stack. Com Tekton, [confira o PipelineRun](#tekton). O roteiro detalhado sobre Workflow abaixo usa Argo. Use os nomes e namespaces do seu ambiente.

Em uma instalação existente, as colunas novas precisam do CRD atualizado. Veja [atualizações com Helm]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Leia o diagnóstico de uma stack {#stack-status}

Confira a [instalação do plugin]({{< relref "/docs/reference/operator-cli" >}}#install). Se aparecer `iacstack: not found`, use `kubectl plugin list` para identificar um wrapper antigo no `PATH`. O plugin v0.8.5 usa um único executável. Verifique o contexto e o namespace antes de consultar a stack.

```bash
kubectl config current-context
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart -o json
```

**Na v0.9.2**, comece por `STATUS` e `NEXT ACTION`. Se `APPROVAL` mostrar `Approved` e o status for `Awaiting authorization`, aguarde. Não aprove o mesmo plano outra vez. Para uma Composition, [identifique a Stack com drift]({{< relref "/docs/reference/operator-cli#operational-status" >}}) antes de investigar o workflow.

Na v0.8.5 ou com `status --legacy` na v0.9.2, o texto mostra campos como `STACK`, `STATE`, `REASON` e, quando há evidência, `DERIVED_REQUEST`, `RUN_REQUEST`, `FAILED_STEP`, `NEXT_ACTION`, `WORKFLOW`, `APPROVAL` ou `EXECUTION_POLICY`. Use JSON em scripts. Código `0` significa que a leitura da stack produziu uma resposta, não que a stack esteja pronta; `2` indica argumentos inválidos e `5`, falha na leitura/validação da stack ou na saída. Se o slot estiver inacessível, a resposta ainda pode sair com `0` e indicar `Forbidden`.

Conceda `get` apenas na `iacstack` e, para diagnosticar pedidos, também no `iacstackreconcilerequest` de mesmo nome, no namespace da stack (`resourceNames` na Role). O comando não consulta o Argo. Para ver passos, logs ou artefatos, use as permissões de leitura apropriadas; um Workflow registrado no status pode já não existir. `Accepted` confirma que um pedido foi aceito, não que a execução terminou nem que recebeu aprovação.

[Campos JSON, estados de pedidos e exemplos](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md#inspect-one-request)

Se aparecer `ExecutionMissing`, confirme que o Workflow e o executor anterior realmente pararam antes de pedir outra execução. Sem autorização técnica no workflow, o controller não pode usar esse controle para impedir um apply que ainda esteja rodando. Confira também se houve mudança parcial no destino e valide o lock do state.

## Investigue as tarefas do Tekton {#tekton}

Consulte `web-stack` no Kind ou `bucket-stack` no EKS. As stacks ficam em `iacstack-quickstart`. Os recursos do motor ficam em `tekton`.

```bash
kubectl iacstack steps web-stack -n iacstack-quickstart --verbose
kubectl -n tekton get pipelineruns,taskruns,customruns
kubectl iacstack logs web-stack -n iacstack-quickstart --step plan --container step-main
```

Compare o UID registrado com o do PipelineRun. O CustomRun de aprovação não tem logs de Pod. Verifique o `plan` pendente e a permissão de leitura do Secret específico da revisão. Se uma TaskRun parar, confira PVCs, digest da imagem e commit do kit. Consulte os [papéis das tarefas]({{< relref "/docs/reference/tekton-roles" >}}).

## 1. Confira o recurso e seus eventos

```bash
STACK_NS=iacstack-quickstart
STACK=web-stack

kubectl config current-context
kubectl get iacstacks -A -o wide
kubectl -n "$STACK_NS" get iacstack "$STACK" -o yaml
kubectl -n "$STACK_NS" describe iacstack "$STACK"
kubectl -n "$STACK_NS" get events \
  --field-selector "involvedObject.kind=IaCStack,involvedObject.name=$STACK" \
  --sort-by=.metadata.creationTimestamp
```

Na `spec`, confira o repositório, caminho e versão em `sourceRef`, os inputs, o alias em `workflowRef.name`, as dependências e se `suspend` está habilitado. Se o alias foi omitido, confira o default na configuração do controller.

No `status`, compare `observedGeneration` com `metadata.generation`. Se forem diferentes, o status pode refletir uma configuração anterior. Se forem iguais, ainda é preciso ler as condições e a fase. Compare a revisão pedida em `spec.sourceRef.version` com a resolução registrada para a tentativa quando disponível.

Comece pela listagem ampla: ela mostra condição, fase, motivo, Workflow e drift. Drift vazio significa que a informação ainda não está disponível. `Waiting` é um sinal da execução e não significa necessariamente aprovação humana. Pra filtrar por time, por exemplo, use `-l team=platform`. Os próximos passos usam Bash e `jq`.

| Campo | Como interpretar |
| --- | --- |
| `status.conditions` | Veja `type`, `status`, `reason` e `message`. A condição explica o que o controller registrou para aquela geração. |
| `status.execution` | Identifica a tentativa registrada pelo alias, nome do Workflow, fase e `intentHash`. Confira `scheduledAt` e `finishedAt` quando presentes. |
| `status.execution.resolvedSource` | Mostra a revisão e o vínculo com o alvo que o executor reportou para essa tentativa. |
| `status.lastCheckTime`, `lastSuccessTime`, `driftPending` | Ajudam a distinguir a última verificação, o último resultado pronto e drift ainda pendente. |

## 2. Abra o Workflow exato da tentativa registrada

Use nome, namespace e UID registrados na execução, não o alias do spec atual. Trocar o alias não muda qual Workflow rodou ou ainda está rodando.

```bash
RUN=$(kubectl -n "$STACK_NS" get iacstack "$STACK" -o json |
  jq -c '.status.execution // {}')
WORKFLOW=$(jq -r '.workflow // empty' <<< "$RUN")
WORKFLOW_NS=$(jq -r '.integration.namespace // empty' <<< "$RUN")
WORKFLOW_UID=$(jq -r '.workflowUID // empty' <<< "$RUN")
jq '{workflowRef, workflow, workflowUID, sequence, attempt, phase,
     generation: .intent.generation}' <<< "$RUN"
```

Se não houver UID, o controller ainda não observou o objeto ou a tentativa é anterior a esse campo. Para tentativas antigas, consulte o [guia de logs e UI do Argo]({{< relref "/docs/operations/argo-ui" >}}). Caso contrário, abra o Workflow e confirme o UID antes de continuar:

```bash
WF=$(kubectl -n "$WORKFLOW_NS" get workflows.argoproj.io "$WORKFLOW" -o json)
jq -e --arg uid "$WORKFLOW_UID" \
  '$uid != "" and .metadata.uid == $uid' <<< "$WF"
```

Só continue se o comando imprimir `true`. Se o Workflow foi removido ou o nome foi reutilizado, não use o objeto substituto. Quando um retry ou uma checagem de drift iniciar outra tentativa, a stack aponta pra nova execução; guarde a referência antiga se ainda estiver investigando aquela tentativa.

## 3. Descubra os steps e leia os logs

Liste os nós que o Argo executou, sem depender de nomes como `plan` ou `apply`:

```bash
jq -r '.status.nodes // {} | to_entries[] |
  [.key, .value.displayName, .value.type, .value.phase] | @tsv' <<< "$WF"
```

Um nó `Suspend` pendente pode ser um gate, mas não garante que haja uma aprovação humana. Nem todo nó tem Pod. Se o Argo compactou ou armazenou o status dos nós fora do objeto, esse comando pode não retornar linhas. Nesse caso, consulte a execução com `argo get` usando um Argo Server que consiga ler esse status.

Pra abrir o log, use em `NODE_ID` o ID da primeira coluna. Encontre o Pod pelo UID do Workflow dono e pelo ID que o Argo registrou, sem tentar adivinhar o nome do Pod:

```bash
NODE_ID='<ID do nó>'
kubectl -n "$WORKFLOW_NS" get pods \
  -l "workflows.argoproj.io/workflow=$WORKFLOW" -o json |
  jq -r --arg uid "$WORKFLOW_UID" --arg node "$NODE_ID" '
    .items[]
    | select(any(.metadata.ownerReferences[]?;
        .kind == "Workflow" and .uid == $uid))
    | select(.metadata.annotations["workflows.argoproj.io/node-id"] == $node)
    | [.metadata.name, ([.spec.initContainers[]?.name, .spec.containers[].name] | join(","))] | @tsv'
```

Copie os nomes do Pod e do container da saída e execute:

```bash
kubectl -n "$WORKFLOW_NS" logs "$POD" -c "$CONTAINER" --timestamps
```

Se o container reiniciou, use `--previous`. Se não aparecer Pod, confira se ele já foi removido ou se o nó escolhido não cria Pod. Consulte logs arquivados apenas se o seu Argo estiver configurado pra guardá-los. Esse fluxo só precisa de acesso de leitura a IaCStacks, Workflows, Pods e `pods/log` nos respectivos namespaces. Não precisa editar Workflows. Os logs e relatórios HTML não são copiados pro status da stack.

Veja [os modos de aprovação e suas permissões]({{< relref "/docs/operations/approval" >}}).

{{< alpha-guide "operations/terminal-approval" >}}

## 4. Correlacione os logs do controller

A `IaCStack` é um recurso da API Kubernetes. Procure as decisões de reconciliação nos logs do Deployment do controller e a execução do Terraform ou OpenTofu nos Pods da pipeline.

```bash
CONTROLLER_NS=iacstack-system

kubectl -n "$CONTROLLER_NS" logs -l app=iacstack-controller \
  -c controller --prefix=true --since=30m
```

O seletor consulta as réplicas do controller. Use os campos JSON `namespace`, `stack`, `workflow` ou `intentHash` quando estiverem presentes para filtrar a tentativa. Se a stack foi recriada com o mesmo nome, compare também o `uid`. Quando disponível no agregador de logs, use a janela da tentativa, do agendamento ao término.

## 5. Identifique o próximo ponto de diagnóstico

| Sintoma | O que conferir |
| --- | --- |
| Nenhum Workflow foi criado | Leia a condição e os eventos. `UnknownWorkflow` indica problema no alias registrado. Confira também dependências, suspensão, existência do WorkflowTemplate no namespace correto e permissões do controller. |
| Workflow existe, mas sem Pod ativo | Abra os nós. Um `Suspend` em execução pode estar aguardando uma decisão. Se a etapa deveria iniciar um Pod, inspecione os eventos do Workflow e as permissões da ServiceAccount no Argo. |
| Pod em `Pending` ou `ImagePullBackOff` | Leia os eventos do Pod para distinguir agendamento, referência da imagem e acesso ao registry. Para imagens de release, confira a tag, o acesso ao registry e a arquitetura dos nodes (Linux/amd64 na release inicial). Para imagens construídas localmente, confirme que a referência correta está disponível aos nós do cluster de destino, pelo registry ou pelo mecanismo de distribuição de imagens. |
| Workflow terminou, mas a stack está bloqueada | Confira a fase e os motivos na stack. Para `InvalidExecutionContract`, confira os nomes dos parâmetros globais e os outputs reportados pelo executor. Leia a decisão do OPA ou da aprovação no próprio Workflow. |
| `ExecutionMissing` | Confirme se Pods e processos de execução terminaram e confira o backend e o lock do state antes de solicitar retry. |
| Drift pendente | Abra o Workflow que reportou o drift, confira o plano e a política de execução. Depois da remediação, confirme a convergência pelo próximo resultado pronto e por `status.driftPending`. |

Ao reportar um problema, inclua a revisão do código, as versões de Kubernetes e Argo e o resultado esperado e observado. Remova credenciais, identificadores privados e dados sensíveis dos manifests, planos e logs compartilhados.

[Observabilidade]({{< relref "/docs/operations/observability" >}}) · [API da IaCStack]({{< relref "/docs/reference/iacstack-api" >}}) · [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}})

## Diagnóstico da CLI e execução

| Sintoma | Verificação |
| --- | --- |
| `go: command not found` | Use o ZIP verificado da versão escolhida. O plugin independente dispensa Go. |
| `exec: iacstack: not found` | Confira a ordem do PATH. Um wrapper antigo pode ocultar o plugin independente. |
| `InvalidOverrides` | Consulte a request e allowedOverrides da stack; não tente chaves arbitrárias. |
| `DERIVED_REQUEST: NotFound` | O slot de reconciliação de mesmo nome pode estar ausente; consulte RunRequests separadamente. |
| Waiting sem ID de aprovação | Confira se o workflow usa gate legado do Argo ou aprovação gerenciada. Não altere status do Workflow como mecanismo normal de aprovação. |
| Logs mostram execução posterior bem-sucedida | Preserve a referência do workflow que falhou e consulte-o com ferramentas Argo/Kubernetes autorizadas antes de expirar a retenção. |
| Envelope de intenção inválido | Confira a compatibilidade do protocolo runner/controller antes de alterar inputs. |

Para a execução atual, use `kubectl iacstack steps STACK -n NAMESPACE` e `kubectl iacstack logs STACK -n NAMESPACE --step STEP`, substituindo os placeholders e usando o nome exato do step. Veja a [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}).

## Diagnóstico da v0.8.5

| Sintoma | Próxima verificação |
| --- | --- |
| `InvalidOverrides` ou tipo recusado | Confira nome autorizado e tipo. `--input replicas=2` envia texto. `--input-json replicas=2` envia número. Use somente valores autorizados e preserve pedidos imutáveis. Não registre o payload. |
| Nome visível, execução bloqueada | Confira precedência do alias estático, namespace, UID do runner e revisão da definição. A remoção do template também impede um novo destroy. |
| Gate ausente ou logs ambíguos no Tekton | Confira os [papéis e o sinal]({{< relref "/docs/reference/tekton-roles" >}}). Use `steps --verbose` para localizar a tarefa e `logs --node ID --container NAME` com os dados observados. A CustomRun não tem pod. Nunca edite o status para retomar. |
| Falha após claim | Confira alvo, state, lock e filhos retidos. Se uma notificação final falhou, não repita o apply para recuperá-la. |

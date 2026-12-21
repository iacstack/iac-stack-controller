---
title: Diagnóstico e solução de problemas
description: Investigue uma IaCStack do status do recurso até a etapa que falhou no Argo.
weight: 5
---

Comece pela stack afetada. O status mostra o que o controller observou, e o Workflow e seus Pods mostram onde a pipeline parou. Os comandos abaixo usam os namespaces do [quickstart]({{< relref "/docs/getting-started" >}}). Substitua os valores pelos do seu ambiente.

Em uma instalação existente, as colunas novas precisam do CRD atualizado. Veja [atualizações com Helm]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Leia o diagnóstico de uma stack {#stack-status}

Para instalar a CLI no seu computador, compile a partir da tag da release usando a versão de Go declarada no `go.mod`. O plugin do kubectl é um wrapper para esse binário, por isso os dois precisam estar no `PATH`.

```bash
git clone --depth 1 --branch v0.4.0 https://github.com/iacstack/iac-stack-controller.git iacstack-v0.4.0
cd iacstack-v0.4.0
mkdir -p "$HOME/.local/bin"
go build -o "$HOME/.local/bin/iacstack" ./cmd/iacstack
install -m 0755 examples/composable-pipeline/kubectl-iacstack "$HOME/.local/bin/kubectl-iacstack"
export PATH="$HOME/.local/bin:$PATH"
kubectl plugin list
```

Com o plugin da v0.4.0, consulte uma stack e o slot de reconciliação de mesmo nome:

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack status hello-stack -n platform-system -o json
```

O texto mostra campos como `STACK`, `STATE`, `REASON`, `DERIVED_REQUEST` e, quando há evidência, `WORKFLOW`, `APPROVAL` ou `EXECUTION_POLICY`. Use JSON em scripts. Código `0` significa que a leitura da stack produziu uma resposta, não que a stack esteja pronta; `2` indica argumentos inválidos e `5`, falha na leitura/validação da stack ou na saída. Se o slot estiver inacessível, a resposta ainda pode sair com `0` e indicar `Forbidden`.

Conceda `get` apenas na `iacstack` e, para diagnosticar pedidos, também no `iacstackreconcilerequest` de mesmo nome, no namespace da stack (`resourceNames` na Role). O comando não consulta o Argo. Para ver passos, logs ou artefatos, use as permissões de leitura apropriadas; um Workflow registrado no status pode já não existir. `Accepted` confirma que um pedido foi aceito, não que a execução terminou nem que recebeu aprovação.

[Campos JSON, estados de pedidos e exemplos](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md#inspect-one-request)

Se aparecer `ExecutionMissing`, confirme que o Workflow e o executor anterior realmente pararam antes de pedir outra execução. Sem autorização técnica no workflow, o controller não pode usar esse controle para impedir um apply que ainda esteja rodando. Confira também se houve mudança parcial no destino e valide o lock do state.

<!-- alpha3-crd-upgrade -->
## Upgrade da alpha.2 para a v0.1.0 {#upgrade-alpha2-alpha3}

O Helm não atualiza as CRDs da pasta `crds/`. Ao sair da alpha.2, atualize `iacstacks.iacstack.io` no lugar e instale a nova `iacstackapprovals.iacstack.io` antes de atualizar o controller. **Não apague nem recrie a CRD existente:** apagar a CRD pode remover as stacks. [Ciclo de vida de CRDs no Helm](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/).

Deixe os workflows ativos terminarem, faça backup das definições das stacks e do state no backend e confirme o contexto do cluster antes de rodar os comandos. Use o pacote exato do chart de destino e os valores da sua release, revisando eventuais overrides das imagens do controller e dos runners. Ajuste o nome e namespace da release se forem diferentes. Baixe primeiro o chart publicado no GHCR:

```bash
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.1.0
```

O comando só baixa o arquivo `iacstack-controller-0.1.0.tgz`. Ele não altera o cluster.

**CRDs gerenciadas por GitOps:** sincronize os dois manifests de destino pela aplicação que já gerencia as CRDs, espere ambas ficarem `Established`, confirme que o UID da CRD existente não mudou e só depois faça o upgrade do Helm com `--skip-crds`. Não rode os `apply` manuais nem transfira a propriedade do GitOps.

**Upgrade manual:** primeiro examine os campos da CRD atual com `kubectl get crd iacstacks.iacstack.io -o yaml --show-managed-fields`. O exemplo para se houver conflito; ele não transfere a propriedade automaticamente:

```bash
(
  set -e
  CHART=./iacstack-controller-0.1.0.tgz
  kubectl config current-context
  workdir=$(mktemp -d)
  trap 'rm -rf "$workdir"' EXIT
  tar -xOf "$CHART" iacstack-controller/crds/iacstack.yaml > "$workdir/iacstack.yaml"
  tar -xOf "$CHART" iacstack-controller/crds/approval.yaml > "$workdir/approval.yaml"
  old_uid=$(kubectl get crd iacstacks.iacstack.io -o jsonpath='{.metadata.uid}')
  test -n "$old_uid"
  kubectl apply --server-side --dry-run=server --field-manager=iacstack-crds -f "$workdir/iacstack.yaml"
  kubectl apply --server-side --dry-run=server --field-manager=iacstack-crds -f "$workdir/approval.yaml"
  kubectl apply --server-side --field-manager=iacstack-crds -f "$workdir/iacstack.yaml"
  kubectl apply --server-side --field-manager=iacstack-crds -f "$workdir/approval.yaml"
  kubectl wait --for=condition=Established --timeout=90s \
    crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io
  test "$old_uid" = "$(kubectl get crd iacstacks.iacstack.io -o jsonpath='{.metadata.uid}')"
  helm upgrade iacstack-controller "$CHART" -n platform-system \
    -f values.yaml --skip-crds --wait --timeout 5m
  kubectl -n platform-system get iacstacks
)
```

**Se o dry-run apontar conflito em `.spec.versions`:** no Kind, o gerenciador desse campo era `helm` na CRD IaCStack existente. Só se você confirmar esse mesmo conflito e quiser transferir o campo para `iacstack-crds`, adicione `--force-conflicts` aos dois comandos de aplicação de `iacstack.yaml` (primeiro o dry-run, depois a aplicação). Não use a opção na CRD de aprovação nem em outro campo ou gerenciador sem investigar. [Propriedade de campos no Kubernetes](https://kubernetes.io/docs/reference/using-api/server-side-apply/#conflicts).

Depois do rollout, confira uma stack existente, o recurso que ela gerencia e o state no backend. Ensaie uma pequena mudança intencional numa stack descartável antes de atualizar um ambiente compartilhado. A [execução no Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497) ensaiou a migração da alpha.2 para a alpha.3 com Terraform e OpenTofu. Esse ensaio não instalou o pacote final v0.1.0 nem rodou no EKS.

## 1. Confira o recurso e seus eventos

```bash
STACK_NS=platform-system
STACK=hello-stack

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
CONTROLLER_NS=platform-system

kubectl -n "$CONTROLLER_NS" logs -l app=iacstack-controller \
  -c controller --prefix=true --since=30m
```

O seletor consulta as réplicas do controller. Use os campos JSON `namespace`, `stack`, `workflow` ou `intentHash` quando estiverem presentes para filtrar a tentativa. Se a stack foi recriada com o mesmo nome, compare também o `uid`. Quando disponível no agregador de logs, use a janela da tentativa, do agendamento ao término.

## 5. Identifique o próximo ponto de diagnóstico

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

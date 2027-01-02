---
title: Como funciona
description: Prepare o controller e o workflow e acompanhe uma IaCStack da intenção ao resultado.
weight: 22
toc_hide: true
hide_summary: true
---

O time pede duas réplicas do NGINX. O recurso `web-stack` descreve o pedido. O controller inicia uma execução em um dos motores, Argo Workflows ou Tekton Pipelines. O runner executa o Terraform. Depois que o workflow verifica a mudança, o controller registra o resultado na Stack.

{{< execution-flow >}}

**Quando o pedido é uma [Composition]({{< relref "/docs/getting-started/composition-kind" >}})**, cada filha passa por esse fluxo. Se apenas o NGINX mudar fora do workflow, a v0.9.2 permite localizar o drift nessa filha. O pai pode mostrar `WaitingForApproval` enquanto o plano aguarda a revisão. Confira a coluna `DRIFT` da filha mesmo durante a espera.

## Acompanhe o Quickstart {#manual}

Comece pelo [Kind ou Kubernetes]({{< relref "/docs/getting-started/quickstart" >}}). Instale um motor. A plataforma registra o alias `terraform-manual` com definição, namespace e identidade de execução autorizados. A Stack também pode indicar a definição pelo nome quando o [perfil autorizado]({{< relref "/docs/getting-started/helm" >}}) permite. Um alias de mesmo nome tem precedência.

| Motor | Instale e registre | Execução e revisão |
| --- | --- | --- |
| Argo Workflows | Argo + WorkflowTemplate | Workflow · revisão antes de retomar a etapa suspensa |
| Tekton Pipelines | Tekton + Pipeline + gate de aprovação | PipelineRun · revisão do Secret vinculado enquanto o CustomRun aguarda |

O `WorkflowTemplate` do Argo ou a `Pipeline` do Tekton define as etapas reutilizáveis. Cada tentativa da Stack gera uma execução dessas etapas, chamada `Workflow` no Argo ou `PipelineRun` no Tekton.

1. **Intenção.** A equipe envia `web-stack` com `iacstack.io/v1beta1`. Um agente GitOps pode sincronizar o mesmo YAML após o merge. Um [RunRequest]({{< relref "/docs/reference/run-requests" >}}) solicita uma operação pontual com ajustes permitidos.
2. **Plano.** O runner busca a revisão fixada do módulo e compara as duas réplicas desejadas do NGINX com o ambiente. Um workflow com [OPA]({{< relref "/docs/tutorials/policy-gate" >}}) pode avaliar o plano salvo antes da decisão.

```bash
kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o wide
kubectl iacstack plan web-stack -n iacstack-quickstart
```

3. **Decisão.** Siga a [revisão]({{< relref "/docs/getting-started/quickstart#review" >}}) para conferir o UID da execução e o Plan ID. Se a tentativa mudar, revise novamente. O Apply também exige autorização técnica e claim.
4. **Evidência.** Após a criação, confira `Verified`, `Confirmed` e duas réplicas prontas. Um plano posterior pode informar `NoChanges`.

```bash
kubectl get iacstack web-stack -n iacstack-quickstart \
  -o jsonpath='{.status.execution.reason} {.status.execution.closure}{"\n"}'
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

## Após a primeira execução

No [exercício de drift no Kind]({{< relref "/docs/getting-started/quickstart#verified" >}}), o NGINX passa a ter cinco réplicas sem alterar o módulo. Dois minutos após o fim da execução anterior, o controller agenda uma checagem. O workflow propõe voltar a duas réplicas. Revise o novo plano antes de aprovar. Depois da correção, confira a Stack e a quantidade real de réplicas.

## Da VPC ao NGINX com Argo Workflows

{{< reconciliation-demo >}}

Este exemplo ilustrativo usa uma oferta de catálogo chamada `bundle`. O time envia uma `IaCStackComposition` chamada `site` no namespace `web-demo`. O parâmetro `message` define o título da página. O vídeo abrevia o digest. Para um pedido real, gere o YAML com a versão e o digest completos do seu catálogo.

| Tempo | O que acontece |
| --- | --- |
| 0:06 | A equipe pede a versão `1.0.0` com `message: Portal`. O controller cria três Stacks. Cada uma tem seu próprio workflow no Argo. |
| 0:14 | `dependsOn` define quem precisa ficar pronto. `inputRefs` indica quais saídas atuais a próxima Stack recebe como entradas. |
| 0:19 | O Terraform cria a VPC. A Stack `web-vpc` publica `vpc_id`, `subnet_id` e a lista `security_group_ids` para `web-ec2`. |
| 0:25 | O Terraform usa a rede para criar a instância EC2. A Stack `web-ec2` publica `instance_id` e o objeto `host_vars`. |
| 0:31 | A Stack `web-nginx` usa esses dados para executar o Ansible via SSM. O playbook instala o NGINX e publica a página com o título “Portal”. |
| 0:37 | Alguém troca o título por “Manutenção” na EC2. O site ainda responde HTTP 200. A comparação com o HTML esperado revela o drift. |
| 0:44 | O operador solicita outra execução de `web-nginx`. O revisor aprova a correção. Após a autorização de escrita, o Ansible restaura a página. |
| 0:52 | O HTML volta a corresponder ao pedido. As três Stacks estão prontas. Apenas `web-nginx` executou duas vezes. |

O [laboratório de servidor web]({{< relref "/docs/labs/web-server" >}}) mostra as três Stacks individuais e a correção solicitada pelo operador. A oferta do vídeo depende da configuração da plataforma. Para experimentar uma Composition localmente, o [Quickstart no Kind]({{< relref "/docs/getting-started/composition-kind" >}}) usa outra oferta, com HTTP Echo e NGINX.

## Exemplo legado · Direct

Este exemplo anterior usa Argo, o alias estático `direct` e um ConfigMap. Mantenha-o separado do laboratório do NGINX.

{{< legacy-direct "Ver o fluxo anterior com OpenTofu sem aprovação manual" >}}

### Antes da primeira execução

1. **Tenha Kubernetes e Argo Workflows rodando.** O Argo precisa observar o namespace que vai receber os Workflows. No lab, é `argo-workflows`. A entrega por GitOps é opcional; este lab não precisa de Argo CD nem de nuvem.
2. **Instale o IaC Stack Controller e registre o alias.** O [chart Helm]({{< relref "/docs/getting-started/helm" >}}) instala o controller, o CRD de `IaCStack` e suas permissões. Nos values, cada alias aponta para um namespace do Argo, um template, a identidade do runner e o mapeamento dos parâmetros. Este é o registro do lab direto:

   ```yaml
   workflows:
     - name: direct
       namespace: argo-workflows
       templateRef:
         name: iacstack-quickstart-direct
       serviceAccountName: iacstack-quickstart
       contract:
         authorization: false
       parameters:
         input:
           intent: intent
         output:
           executionBinding: execution-binding
           executionResult: execution-result
   ```

   A stack escolhe o alias `direct`. O mapeamento de saída diz ao controller quais parâmetros globais do Argo carregam a fonte resolvida e o resultado da execução. Neste exemplo isolado não há autorização técnica nem aprovação humana.
   Uma instalação pode registrar vários aliases na mesma lista `workflows`. Por exemplo, uma stack seleciona `direct` em `spec.workflowRef.name`, enquanto outra seleciona `governed`. Cada alias pode ter seu próprio template, ServiceAccount e contrato. Se a stack não indicar um alias, o controller usa o `defaultWorkflow` configurado. Veja [como registrar seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}).

3. **Aplique o conjunto de manifests do workflow.** Ele contém o ServiceAccount do runner e suas permissões, o ConfigMap de scripts e o `WorkflowTemplate`. O ServiceAccount permite ao pod reportar os resultados das tarefas e acessar o destino e o backend de state. O template define a etapa inicial, recebe o JSON `intent`, escolhe a imagem do runner e chama o script montado `validate-plan-apply.sh`. Ele publica os arquivos gravados pelo runner nas duas saídas mapeadas. É aqui que você coloca seus scripts e ferramentas, não no controller.

[Veja o exemplo completo de WorkflowTemplate e alias]({{< relref "/docs/tutorials/create-workflow" >}}) · [Siga o Quickstart Manual]({{< relref "/docs/getting-started/quickstart" >}})

### 1. Declare a stack

Este é o manifesto Direct legado. Ele cria um ConfigMap com um módulo pequeno de OpenTofu.

```yaml
{{< quickstart-stack >}}
```

- **`sourceRef`** identifica onde está o módulo e qual revisão usar. Neste laboratório, o workflow resolve `main` para um commit concreto antes de executar.
- **`workflowRef.name`** seleciona um alias registrado pelo operador. Aqui, `direct` aponta para o WorkflowTemplate de aplicação direta.
- **`inputs`** fornece os valores que o workflow encaminha ao módulo. Neste caso, `message` vira o conteúdo do ConfigMap.
- **`lifecycle.deletionPolicy`** define o que acontece ao excluir a stack. `Retain` preserva o recurso gerenciado. `Destroy` solicita uma execução de teardown.

O mesmo manifesto pode ser aplicado com `kubectl` ou entregue por GitOps. [Referência da API]({{< relref "/docs/reference/iacstack-api" >}})

### 2. Da declaração ao workflow

1. **O controller vê a stack.** Ele verifica se a stack pode executar, incluindo alias, dependências e suspensão. Cria uma tentativa e dispara no Argo um Workflow a partir do template registrado. A operação, a fonte, os inputs e a identidade da tentativa vão em `intent`.
2. **O Argo sobe o pod.** Ele executa a imagem e o script configurados com o ServiceAccount do runner. No lab direto, o script chama `iacstack intent read` para validar e ler a intenção, resolve o módulo para um commit e roda validate, plan e apply do OpenTofu quando há mudança.
3. **O resultado volta pelo Argo.** O runner usa a CLI em Go `iacstack` para escrever os arquivos do contrato. O Argo publica `execution-binding` e `execution-result`; o controller observa o Workflow e atualiza o status da stack. A CLI facilita a integração, mas você pode usar outro runner ou implementar o mesmo contrato.
4. **Controles opcionais ficam no workflow.** Um fluxo manual salva o plano e espera alguém aprovar ou rejeitar. OPA pode acrescentar uma decisão de política. Se a autorização técnica estiver habilitada, o workflow pede autorização para a tentativa atual e confirma o direito de executar antes do apply. A pessoa aprova a mudança; o controller autoriza a tentativa. Um plano rejeitado não chega ao apply.

[Contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) · [Referência da CLI]({{< relref "/docs/reference/execution-cli" >}}) · [Integração com Argo]({{< relref "/docs/how-it-works/argo-workflows" >}})

### 3. Acompanhe o resultado

Comece pelo status no Kubernetes. O campo `status.execution.workflow` identifica a execução no Argo.

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflow}'
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
```

O resultado `Ready` indica uma execução concluída para aquela intenção. A razão ajuda a distinguir `Verified`, quando o workflow aplicou e verificou a mudança, de `NoChanges`, quando o plan confirmou o estado atual. Para a [aprovação gerenciada]({{< relref "/docs/operations/approval" >}}), confira o plano e registre a decisão com `kubectl iacstack`. Se a tentativa falhar ou for bloqueada, compare a condição da stack com o resultado e os logs do workflow.

### 4. Reconcilie após a primeira execução

No laboratório, mudar `spec.inputs.message` inicia uma nova tentativa e altera o ConfigMap. Em um ambiente governado, uma stack também pode depender de outra, agendar uma checagem de drift e usar uma política de exclusão diferente. Por exemplo, se `governed` for um alias cadastrado:

```yaml
spec:
  workflowRef:
    name: governed
  dependsOn:
    - name: network
  reconciliation:
    driftCheckInterval: 24h
  lifecycle:
    deletionPolicy: Retain
```

Esse trecho é parte de uma stack. O workflow precisa implementar a checagem e reportar o resultado para o controller. O intervalo agenda a tentativa. A política do workflow define se o drift fica para revisão ou se pode ser corrigido automaticamente. Veja [gatilhos de reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [modos de aprovação]({{< relref "/docs/operations/approval" >}}).

[Arquitetura e responsabilidades]({{< relref "/docs/architecture" >}}) · [Operação]({{< relref "/docs/operations" >}})

{{< /legacy-direct >}}

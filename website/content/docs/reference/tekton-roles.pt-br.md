---
title: Papéis das tarefas no Tekton
description: Vincule plano, decisão humana e resultado verificado à mesma PipelineRun.
weight: 21
---

**Candidata v0.8 experimental. Homologação pendente.** Argo continua sendo o padrão. Instale Tekton Pipelines separadamente e habilite o [perfil autorizado]({{< relref "/docs/getting-started/helm#rbac-and-namespaces" >}}). A plataforma controla a Pipeline, as credenciais e as permissões. Quem cria a stack seleciona uma definição permitida.

## Escolha quem publica cada resultado

Imagine que um plano alimente verificações de segurança e custo em paralelo. Uma tarefa de política aguarda ambas e publica a decisão. Marque essa tarefa com `v1.plan`. Uma tarefa de revisão pode aguardar uma pessoa. Uma terceira tarefa pode conferir o destino antes de a última obter o claim, aplicar e verificar a mudança. Somente a última produz o resultado contratual da escrita. O controller não examina o relatório de segurança nem impõe o grafo.

| Marcador literal | Produtor | Evidência |
| --- | --- | --- |
| `v1.plan` | Uma TaskSpec inline | TaskRun concluída com sucesso e Results `signal`, `decision` e `plan-id` do tipo string. |
| `v1.approval` | No máximo uma tarefa personalizada `IaCStackApprovalGate` | CustomRun vinculada ao ID exato do plano quando o sinal exige aprovação. |
| `v1.apply` | Uma TaskSpec inline para workflows que podem escrever | TaskRun que verifica o efeito e publica `result`. Inclui destroy. |
| Ausente | Tarefas auxiliares | A saída pode alimentar a política. Ela não substitui um Result contratual. |

Inclua o marcador em `spec.tasks[].params`. Declare o parâmetro também na tarefa inline. Os trechos mostram os campos de quem publica o plano. Acrescente os passos confiáveis na sua Pipeline.

```yaml
params:
  - {name: iacstack-contract-role, value: v1.plan}
  - {name: intent, value: "$(params.intent)"}
  - {name: uid, value: "$(context.pipelineRun.uid)"}
```

```yaml
taskSpec:
  params:
    - {name: iacstack-contract-role, type: string}
    - {name: intent, type: string}
    - {name: uid, type: string}
  results:
    - {name: signal, type: string}
    - {name: decision, type: string}
    - {name: plan-id, type: string}
```

Use passos inline para plano e apply. Reserve `iacstack-contract-role` para os parâmetros das tarefas. Um gate exige também o produtor de apply. No gate, passe somente marcador e ID do plano. Use um timeout positivo se o configurar.

A string `intent` leva um único [envelope JSON]({{< relref "/docs/reference/execution-contract" >}}). Para apply, passe a mesma intenção e UID, além do `plan-id` exato. Para aprovação, passe o marcador correspondente e `plan-id` à tarefa personalizada conhecida de `iacstack.io/v1alpha1`. O motor cria uma CustomRun `tekton.dev/v1beta1`. Essa espera dispensa pod de runner. Pode permanecer um auxiliar de armazenamento.

## Siga o sinal

- **Allow.** Mudanças Direct ou aprovadas por política podem dispensar revisão humana. Exija o plano vinculado e a TaskRun de apply em execução antes da concessão técnica. O runner deve aguardar a autorização e obter o claim antes de escrever.
- **RequireApproval.** Exija a entrega da `IaCStackApproval` exata e aceita ao gate legítimo antes do apply. Pular a tarefa, retomar uma ramificação ou ver uma condição de sucesso não substitui a decisão. Recusa, expiração e cancelamento bloqueiam a mudança.
- **Deny ou NoChanges.** Ambos dispensam gate e impedem escrita na infraestrutura. Uma definição que apenas gera planos pode omitir a tarefa de apply nesses caminhos. NoChanges não comprova destroy. Esse perfil não substitui a CheckRequest isolada de leitura.
- **Resultado ausente ou contraditório.** Confira produtor, UIDs nativos e status. Uma tarefa pulada não significa Allow. Não repita uma possível escrita para recuperar uma notificação que falhou.

Leia o preview sanitizado com permissão de obter o **Secret imutável específico da revisão**. Confira UID, digest e identidade do plano. Proteja o plano salvo privado separadamente, inclusive no Allow. Consulte [steps, histórico e logs]({{< relref "/docs/reference/operator-cli#history" >}}) para examinar as evidências retidas. A CustomRun não tem log de pod.

## Publique com segurança

Só mantenedores confiáveis devem publicar definições ou iniciar workloads com a conta do runner. Restrinja nomes, imagens imutáveis, referências e inputs na admissão. O digest do spec pai cobre somente a referência externa. Exija dependências auxiliares imutáveis verificáveis ou mantenha-as inline. O marcador é informação pública. Um claim identifica a tentativa e a PipelineRun, sem atestar qual TaskRun chamou a API.

Use matrix, retries idempotentes e notificações finais somente para auxiliares em clusters compatíveis. Mantenha produtores fora de matrix e `finally`. Não oculte falhas nem habilite retries nativos de tarefas ou passos dos produtores. Não permita que auxiliares alterem infraestrutura. Proteja scripts, sidecars e hooks. Preserve a conta configurada e use apenas o vínculo disponível do workspace `work`.

Pipelines sem marcador mantêm o perfil literal da v0.6. Qualquer marcador reservado seleciona a validação explícita. Papéis ou nomes duplicados, marcador dinâmico e ausência do produtor de plano bloqueiam o perfil. Atualize primeiro o controller e os leitores. Encerre tentativas e restaure definições literais compatíveis antes do [rollback]({{< relref "/docs/operations/helm-lifecycle#legacy-inputs" >}}).

# RFC-005 — Janelas de mudança e congelamento operacional

- **Status:** Proposta para avaliação, implementação e homologação. Não representa recurso publicado.
- **Baseline:** IaC Stack Controller v0.5.0.
- **Roadmap:** evolução de governança operacional, independente da RFC-004; prioridade e release a definir.
- **Relacionados:** [contrato de execução](../iacstack-execution-contract.md), [aprovação gerenciada](../managed-approval.md), [gatilhos](../reconciliation-triggers.md), [RFC-001: Policy Gate](rfc-001-iac-policy-gate-integration.md), [RFC-002: observabilidade](rfc-002-observability-grafana.md), [RFC-003: OnDemand](rfc-003-ondemand-overrides.md), [RFC-004: Backstage](rfc-004-backstage-integration.md).

## 1. Problema e objetivo

Times de plataforma precisam limitar quando mudanças de infraestrutura podem iniciar: manutenção noturna, fechamento contábil, campanhas comerciais ou incidente. Hoje o agendamento de drift define **quando verificar**, não uma autorização temporal para modificar. Suspender a stack interrompe novas reconciliações e não atende à necessidade de continuar verificando drift durante um congelamento.

A proposta é oferecer janelas opt-in de autorização temporal, agnósticas ao executor, para provisionamento, remediação, destruição explícita e ações Day 2. A observação, planejamento e coleta de evidências continuam conforme o workflow de referência e sua identidade; nenhuma mudança de infraestrutura é autorizada fora do período permitido.

Exemplo: cartões em produção podem alterar infraestrutura entre 22h e 02h, mas ficam congelados durante o fechamento mensal. Uma stack detecta drift às 14h, informa que precisa de uma mudança e aguarda até a próxima janela válida. O operador acompanha tudo pela CLI, Grafana e, quando implementado, Backstage.

## 2. Responsabilidades

| Componente | Responsabilidade |
| --- | --- |
| Kubernetes/API e time de plataforma | Autorização das pessoas que administram políticas temporais, segregação de namespaces e configuração versionada. |
| IaC Stack Controller | Resolver política efetiva, calcular janelas, impedir autorização de mudança quando fechada, observar claim, reavaliar tentativas pendentes e publicar estado/reason. |
| Workflow registrado / runner | Separar passos sem mutação de passos mutáveis, solicitar autorização antes da mudança, fazer claim da autorização vigente e verificar prazo/identidade imediatamente antes da ação; nunca executar mutação sem autorização válida. |
| IaC Policy Gate / aprovação humana | Decidir política técnica e aprovação do plano/ação; uma janela aberta não substitui esses controles. |
| Grafana / Backstage / CLI | Mostrar motivo, próxima janela e estado, sem conceder autorização ou abrir exceções implicitamente. |

O controller continua sem interpretar comandos Terraform, Ansible ou shell. Uma janela não limita ações externas de outros sistemas na cloud, e não torna seguro um workflow que efetua mutações antes de solicitar autorização. A garantia se restringe a integrações confiáveis que cumprem o contrato.

## 3. Modelo proposto

### 3.1 Política declarativa administrada pela plataforma

Proposta de configuração global versionada no controller (sintaxe ilustrativa; schema definitivo após desenho técnico). As regras podem atingir namespaces, stacks e, quando aplicável, aliases de workflow. Começar com escopo de namespace e regras globais; ampliar seletores somente se necessário. `deny` prevalece; nenhuma stack pode desabilitar ou ampliar uma regra obrigatória de seu namespace por inputs, réplicas, alteração de alias ou pedido OnDemand. Seletores de rótulo só são válidos como fronteira de governança quando protegidos por RBAC/admissão.

```yaml
# Exemplo proposto de configuração do Platform Team.
changeWindows:
  - name: production-maintenance
    namespaces: [cartoes-prd]
    kind: allow
    cron: "0 22 * * *"
    duration: 4h
    timeZone: America/Sao_Paulo
  - name: monthly-close
    namespaces: [cartoes-prd]
    kind: deny
    cron: "0 0 1 * *"
    duration: 24h
    timeZone: America/Sao_Paulo
```

Uma regra pode também representar congelamento pontual com início/fim absolutos UTC, administrado por GitOps pela equipe responsável. Não exigir um novo CRD inicialmente se a configuração do controller comportar as regras e sua distribuição/versionamento entre réplicas de forma consistente. A decisão final sobre atualização dinâmica e schema fica para refinamento.

### 3.2 Semântica de avaliação

- Fora do escopo da política, preservar exatamente o comportamento da v0.5.0. Nenhuma janela configurada não significa bloqueio.
- Regra aplicável `allow`: iniciar mutação somente dentro de alguma janela permitida do conjunto, respeitando restrições obrigatórias globais e locais. `deny` aplicável sempre bloqueia em sobreposição; escopos não podem enfraquecer restrições globais.
- Intervalos meio-abertos: início inclusivo, fim exclusivo. Calendário com cron de cinco campos, duração positiva limitada e timezone IANA explícito; tratar cruzamento da meia-noite, DST, intervalos sobrepostos e reinício. Timestamps efetivos em UTC.
- Configuração inválida ou política aplicável indisponível nunca vira autorização livre. Rejeitar configuração inválida antes da aplicação; se o controller não puder estabelecer política válida, negar novas autorizações no escopo afetado, com diagnóstico visível. Mudanças de configuração não podem ter brecha durante rollout/leader election.
- A janela regula **início de mutação**. Operação já autorizada, iniciada e em andamento pode concluir/verificar de forma segura mesmo após o fechamento. Não interromper apply no meio nem prometer fim de toda mutação no horário. Uma nova operação independente precisa de nova autorização. Se alguém exigir encerramento dentro da janela, workflow trata duração/limites adequados, pois duração real não é controlável pelo controller.

## 4. Integração com autorização, fila e reconciliação

Fluxo de referência:

```text
Git / cron / pedido / evento
  -> prepare / check / plan
  -> policy + eventual aprovação
  -> authorizationRequest (mudança concreta)
  -> controller: intenção válida + dependências + janela aberta?
     Não: aguardar janela sem aplicar
     Sim: autorização vinculada e limitada ao período
  -> claim vigente + operação mutável
  -> verify / executionResult
```

- As verificações e planos não mutáveis podem acontecer fora da janela por workflow compatível. `NoChanges` continua sendo resultado válido. Drift detectado permanece pendente até verificação real; nunca marcar Verified apenas porque a janela fechou.
- Avaliar temporalidade tanto antes do grant técnico quanto na fronteira do claim e imediatamente antes de iniciar a mutação. Ao conceder autorização, vincular à mesma tentativa/Workflow UID/intent/plan e versão da política, limitar validade ao fim da janela e expiração das demais aprovações. Revisão de contrato deve fechar a corrida grant/claim/fechamento com verificação confiável do relógio, expiração, precondições e testes no mecanismo de claim/admissão; se essa garantia não puder ser demonstrada, manter operação bloqueada. Não confiar só em um sleep ou relógio informado pelo cliente.
- Quando fecha a janela ou uma nova política impede a mudança antes do claim, revogar grant pendente e não iniciar escrita. Claim aceito e efetivo não autoriza reuso depois de reinício, nova tentativa ou alteração de intenção; preservar o tratamento de concorrência e recuperação existente.
- Uma autorização humana ou Allow do Policy Gate pode ocorrer fora da janela, mas nunca autoriza bypass temporal. Plano, política, aprovação e intenção precisam continuar válidos. Se expirarem, reagendar nova preparação/plano e obter nova revisão quando exigida. Nunca manter lock de state indefinidamente aguardando horário.
- Escolher espera limitada do workflow ou encerramento sem mutação seguido de reagendamento na janela, conforme contrato e validade dos artefatos. Espera temporal é condição operacional, não erro para consumir retry; preservar exclusividade por stack e evita loops/requeue excessivos. Em OnDemand, manter identidade e snapshot do pedido, sem coalescer pedidos distintos nem executar alvo obsoleto. Pedidos novos seguem as regras de fila e dependência existentes.
- `contract.authorization: false` não permite controlar a fronteira de mutação; escopo com janela obrigatória deve rejeitar esse workflow antes de iniciar, com motivo acionável. Não liberar apply legado fora da regra. Stacks sem política continuam compatíveis.
- `suspend`, cancelamento, aprovação negada, dependência não atendida, revisão obsoleta e política Deny continuam prevalecendo. Abrir a janela não executa stack suspensa nem cancela um Deny. Não inventar ações de break-glass ou permitir override de janela nos runtimeOverrides. Exceção emergencial futura exigirá RFC própria; alterações de política só via fluxo autorizado/auditado da plataforma.
- Destroy explícito e lifecycle Destroy na exclusão são mudanças mutáveis e passam pelos mesmos gates. A exclusão durante freezer não deve remover finalizer e perder responsabilidade de limpeza nem forçar destruição. Retain continua independente quando não há operação mutável.

## 5. Operabilidade e evidência

Proposta de reason `WaitingForChangeWindow` (nome e schema finais após design), separado de WaitingApproval, Failed, Suspended e Drifted. A CLI deve mostrar, quando comprovado, política aplicada, motivo (fora da janela ou freeze), próxima abertura UTC/local, intervalo observado, identidade/versão da política e tentativa. Não inventar próxima abertura quando regras não têm janela futura calculável.

Prometheus: gauge das stacks aguardando janela e contadores agregados de bloqueios temporais, com cardinalidade limitada (sem UID de Workflow ou timestamp em labels). Grafana: card, filtro e drilldown nas stacks, alertas opcionais de espera prolongada. Backstage: exibir estado e horário na RFC-004 sem botão de bypass. Evidência por tentativa registra decisão temporal, política/revisão, validade, vínculo ao grant/claim e timestamps disponíveis; não incluir segredo, state ou plano bruto. A documentação apresenta exemplo simples em Kubernetes genérico; segurança e política administrativa em guia separado.

## 6. Plano e homologação

1. Refinar schema/configuração, relógio, autoridade, precedência, limites, atualização dinâmica e contrato de grant/claim. Definir compatibilidade aditiva e reasons.
2. Implementar avaliação determinística com clock injetável, espera/requeue, integração de autorização, status e métricas. Qualificar o contrato com runner compatível; preservar versão antiga quando janela ausente.
3. Publicar workflows de referência Terraform/OpenTofu e Day 2, sem nova linguagem de pipeline. Documentação EN/PT-BR com exemplo de janela noturna e freeze.
4. Homologar no Labs, em cluster Kubernetes, com evidência de ausência de mutações fora da janela. EKS/produção não presumidos; avaliação de release separada.

| ID | Cenário de aceite |
| --- | --- |
| W01 | Stacks sem política: comportamento v0.5.0 preservado, inclusive upgrade e contrato legado. |
| W02 | Antes da abertura, detectar drift/NoChanges sem mutação; result e reason coerentes. |
| W03 | Allow/deny sobrepostos, janela cruza meia-noite, IANA/DST, bordas, freeze pontual, próxima abertura e deny global. |
| W04 | Política Allow e aprovação válida aguardam janela; Deny/rejeição nunca aplicam dentro da janela. |
| W05 | Fechamento ou alteração de política entre grant, claim e mutação: nenhuma escrita fora da política; corrida exercitada com duas réplicas e reinício. |
| W06 | Operação autorizada e iniciada antes do fechamento conclui/verifica com segurança, sem iniciar segunda mutação indevidamente. |
| W07 | Plano/intent/generation/approval expiram enquanto esperam: nova revisão/plan sem reutilizar autorização obsoleta, nenhum lock indefinido. |
| W08 | OnDemand dois pedidos independentes, parâmetros e alvo originais, suspensão/retry/idempotência; janela não agrega nem perde pedidos. |
| W09 | Destroy explícito/deleção Destroy aguarda, Retain preservado; nenhum finalizer perdido durante espera; teste de incompatibilidade authorization:false. |
| W10 | CLI, métricas, evidência e Grafana discriminam janela versus aprovação/drift/falha; usuário sem permissão não enfraquece política via CR, alias ou request. |
| W11 | Mudança de política global/local, reload inválido, failover/clock/pod restart; não abrir brecha nem executar em duplicidade. |
| W12 | Terraform/OpenTofu e operação Day 2 com workflow confiável; mesmas regras temporais sem semântica de ferramenta no controller. |

A aprovação da RFC não significa aceite dos cenários. Liberar recurso somente após essas garantias e análise de compatibilidade.

## 7. Fora do escopo inicial

- Cron externo, calendário corporativo/iCal, integração CAB/ServiceNow e exceções break-glass automáticas.
- Suspender arbitrariamente pipelines, matar apply ativo, rollback automático ou garantir que a mudança termine dentro da janela.
- Substituir Policy Gate, aprovação, state locking, RBAC, Argo Workflows ou identidade cloud.
- Reimplementar regras específicas de Terraform, Ansible ou cloud no controller.
- Preview de pull request ou builder de workflows.

## 8. Referência de mercado

- [Burrito — Sync Windows](https://docs.burrito.tf/latest/user-guide/sync-windows/): padrão de controle temporal de execução com allow/deny. A proposta do IaC Stack adapta o conceito ao contrato de autorização genérico, mantendo as verificações de drift e operações Day 2.

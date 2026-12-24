# RFC-005 — Janelas de remediação de drift

- **Status:** Proposta para avaliação, implementação e homologação. Não representa recurso publicado.
- **Baseline:** IaC Stack Controller v0.5.0.
- **Roadmap:** evolução de governança operacional, independente da RFC-004; prioridade e release a definir.
- **Relacionados:** [contrato de execução](../iacstack-execution-contract.md), [gatilhos](../reconciliation-triggers.md), [RFC-001: Policy Gate](rfc-001-iac-policy-gate-integration.md), [RFC-002: observabilidade](rfc-002-observability-grafana.md), [RFC-003: OnDemand](rfc-003-ondemand-overrides.md), [RFC-004: Backstage](rfc-004-backstage-integration.md).

## 1. Problema e objetivo

Times de plataforma precisam decidir quando uma divergência detectada automaticamente pode ser corrigida. Por exemplo, um desvio em produção detectado às 14h deve ser visível imediatamente, mas sua remediação automática pode aguardar uma janela entre 22h e 02h ou um congelamento de fechamento contábil. Hoje o agendamento de drift define quando verificar; suspendê-lo perderia a visibilidade durante o congelamento.

A proposta é oferecer janelas opt-in **exclusivamente para autorizar remediação no ciclo periódico de drift** (intervalo/Cron) de stacks Continuous. Detecção e observação continuam fora da janela. O controller permanece agnóstico ao motor de execução.

**Decisão de escopo:** não é uma janela geral de apply, implantação ou ação operacional. A criação de uma stack, a alteração declarativa da intenção, pedidos explicitamente acionados pela API/CLI e operações OnDemand seguem a governança vigente, independentemente dessa janela. Mudanças humanas planejadas não ficam retidas por um calendário cujo propósito é limitar as correções automáticas de drift.

## 2. Escopo por tipo de execução

| Origem da execução | Comportamento |
| --- | --- |
| Criação da IaCStack | Fluxo normal, incluindo apply inicial, dentro ou fora da janela. |
| Alteração declarativa da intenção (por exemplo GitOps) | Fluxo normal, incluindo apply de nova versão/inputs, dentro ou fora da janela. |
| Checagem periódica de drift por intervalo/Cron | Detecta e reporta drift a qualquer hora; só inicia a remediação mutável na janela permitida, mantendo gate e aprovação existentes. |
| ReconcileRequest explícito e RunRequest/OnDemand | Fluxo normal da sua origem; um pedido não é automaticamente a remediação periódica e não herda sua espera. |
| Destruição/lifecycle explícito | Contrato vigente; não sujeito a janela de drift. |
| Retry | Herda o tipo e identidade da tentativa original; retry de drift não vira apply explícito para escapar da janela. |
| Stack sem política de janela | Comportamento atual preservado; nenhuma migração obrigatória. |

O controller identifica a origem por metadados confiáveis de agendamento e snapshot da tentativa, não por label ou parâmetro livre do solicitante. Não confundir a categoria de execução com uma etapa Terraform chamada apply. Cron de verificação de drift continua separado do calendário de remediação. Revisões novas da intenção não devem ser retidas por uma espera pendente de drift; respeitar o cancelamento/claim e a exclusividade já existentes.

## 3. Responsabilidades

| Componente | Responsabilidade |
| --- | --- |
| Time de plataforma / API Kubernetes | Administrar política temporal versionada, com escopo e permissões definidos. |
| IaC Stack Controller | Identificar tentativa de drift periódico, resolver política efetiva, calcular janela, impedir autorização de remediação quando fechada, reagendar/reavaliar e publicar reason. |
| Workflow registrado / runner | Detectar e reportar drift, separar checks sem mutação de remediação, solicitar autorização antes da escrita, verificar grant/claim e executar/confirmar resultado. |
| IaC Policy Gate / aprovação humana | Decidir política e aprovação da mudança específica; janela aberta não substitui os controles. |
| Grafana / Backstage / CLI | Mostrar drift, motivo de espera, próxima janela e evidência. Nenhuma interface concede bypass da governança. |

A garantia se restringe aos workflows confiáveis que cumprem o contrato; não impede um operador autorizado a executar outra mudança explícita nem limita outros sistemas externos. A janela não equivale a freeze global da cloud ou a controle de Change Management.

## 4. Modelo proposto

Configuração opcional da plataforma no controller (sintaxe ilustrativa, não implementada). Priorizar regras globais e por namespace; avaliar escopo de stacks somente quando necessário. Seletores não podem ser manipulados para alterar a classificação de uma tentativa de drift. Regras obrigatórias não são sobrescritas por runtimeOverrides, alias ou alteração livre da spec.

```yaml
# Exemplo proposto: somente remediação periódica de drift.
driftRemediationWindows:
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

- Sem regra aplicável: comportamento atual. Com allow: remediação só dentro de janela permitida, respeitando todos os escopos obrigatórios. Deny aplicável prevalece sobre allow. Opcionalmente, contemplar freeze pontual com início/fim UTC, limitado à remediação de drift.
- Intervalos meio-abertos: início inclusivo e fim exclusivo. Cron de cinco campos, duração positiva limitada e timezone IANA explícito. Tratar meia-noite, sobreposição, DST, reinício e timestamps UTC.
- Configuração inválida deve ser rejeitada antes da aplicação. Quando não puder estabelecer uma política aplicável válida, bloquear remediação periódica afetada, com diagnóstico. Não bloquear criação/alteração explícita ou OnDemand por essa política.
- Definir inicialmente o modelo sem novo CRD se configuração global atender ao versionamento e distribuição consistente entre réplicas. Formato definitivo e atualização dinâmica a fechar no desenho.

## 5. Fluxo de execução

```text
Intervalo / cron de drift
  -> check / plan
  -> sem drift: NoChanges
  -> drift: reportar divergência; política + eventual aprovação
  -> autorização técnica: janela de remediação aberta?
      não: aguardar, drift permanece visível
      sim: grant válido + claim + remediação + verify
```

- Autorização/claim seguem o contrato atual. A evolução proposta adiciona a condição temporal somente à tentativa de remediação periódica. Avaliar antes do grant, no claim e imediatamente antes de iniciar a remediação, vinculando grant/validade à identidade da tentativa, plano, política e intenção observada. Fechar corrida de janela/claim mediante relógio confiável, prazo, precondições e revisão do mecanismo de claim/admissão; se não for possível comprovar elegibilidade, não iniciar a remediação.
- Checagens sem mutação e resultado NoChanges continuam fora da janela. Drift reportado segue pendente até verificação; janela fechada não é falha nem ausência de drift.
- Durante a espera, nova revisão da intenção segue regras existentes de cancelamento/claim; o novo apply explícito tem sua classificação própria. Se claim já aceito e operação efetivamente iniciada, acompanhar a conclusão e verificação com segurança ainda que a janela feche; não matar apply ativo, não reutilizar grant em outra tentativa. A janela controla início de correção, não duração garantida.
- Planos/aprovações podem expirar enquanto esperam; evitar retenção indefinida de locks. Replanejar/verificar e obter nova revisão quando exigida, preservando a identidade da intenção. Definir espera limitada ou término sem remediação com reagendamento no calendário, sem consumir retries por espera normal.
- Uma integração sem `contract.authorization` não oferece a fronteira de mutação necessária. Para stacks com janela obrigatória de drift, a checagem fora da janela precisa de workflow compatível que preserve o contrato; se não houver garantia de execução somente leitura, impedir a tentativa periódica afetada, sinalizando incompatibilidade. Não alterar as outras origens de execução desse workflow ou stacks sem janela.
- Suspend, dependências, deny de política, rejeição, intenção obsoleta e ausência de autorização continuam valendo. Abrir janela não substitui qualquer gate. Evitar requeue excessivo e corrida de réplicas.

## 6. Observabilidade e evidência

Proposta de reason `WaitingForDriftRemediationWindow` (nome/schema finais após refinamento), separado de WaitingApproval, Failed e Suspended. A CLI deve mostrar drift detectado, razão da espera, política aplicada, próxima abertura UTC/local quando calculável e tentativa associada. Não mostrar sucesso ou conclusão da correção sem evidência.

Prometheus/Grafana: gauge de stacks aguardando janela de remediação e contadores de esperas com cardinalidade controlada; drilldown e alertas opcionais de drift persistente. Backstage poderá apresentar esse motivo no stack detail e fleet. Registrar evidência da classificação periódica, política/revisão temporal e grant/claim, sem segredo ou state. Documentação EN/PT-BR com exemplo de produção em Kubernetes genérico e sem prometer qualificação ainda não executada.

## 7. Plano de implementação e homologação

1. Refinar classificação confiável de trigger, schema/configuração, relógio, precedência, atualização dinâmica, semântica de grant/claim e compatibilidade aditiva.
2. Implementar avaliação determinística, espera/requeue, integração à autorização de drift, status/métricas; adaptar workflows confiáveis sem introduzir linguagem de execução.
3. Criar padrão didático Terraform/OpenTofu e exemplo de drift de configuração (Ansible) no Labs, mantendo o contrato agnóstico.
4. Qualificar cenários de isolamento temporal e regressão das outras origens. Determinar release após evidência.

| ID | Cenário de aceite |
| --- | --- |
| W01 | Stack sem janela preserva comportamento v0.5.0, inclusive upgrade. |
| W02 | Checagem periódica fora da janela detecta e reporta drift sem remediar; NoChanges continua válido. |
| W03 | Allow/deny sobrepostos, janela cruzando meia-noite, IANA/DST, bordas, freeze pontual e próxima abertura. |
| W04 | Dentro da janela, drift passa por política/aprovação e remedeia; Deny/rejeição nunca aplica. |
| W05 | Fechamento ou política alterada entre grant/claim/escrita impede início de remediação; corrida, failover e duas réplicas. |
| W06 | Remediação comprovadamente iniciada antes do fechamento conclui/verifica com segurança; sem reutilização de grant. |
| W07 | Plano/approval expira durante espera, replanejar/revisar sem manter state lock indefinido; retry de drift continua sujeito à janela. |
| W08 | Criação e atualização declarativa executam o fluxo normal fora da janela, inclusive nova revisão enquanto drift aguarda (sem duplicar operação). |
| W09 | RunRequest/OnDemand, pedido explícito de reconciliação, destroy explícito e lifecycle continuam governados pelo contrato atual, sem depender da janela. |
| W10 | Suspensão/dependências preservadas; CLI/Grafana distinguem espera de remediação de falha/aprovação; nenhum vazamento de evidência. |
| W11 | Política inválida/indisponível e workflow sem autorização não liberam remediação periódica insegura; ausência de janela mantém legado. |
| W12 | Terraform/OpenTofu e Ansible com workflow de drift compatível: mesmo controle temporal agnóstico, sem alteração da intenção/base ou state. |

A aprovação da RFC não significa aceite desses cenários. A implementação precisa comprovar que nenhuma das origens explícitas foi bloqueada indevidamente e que remediação periódica não começa fora da janela.

## 8. Fora do escopo

- Controle temporal geral de provisionamento/deploy/apply, operações OnDemand, pedidos explícitos e destruição.
- Aprovação CAB/ServiceNow, calendário empresarial, break-glass automático ou autorização extraordinária.
- Interrupção forçada/rollback de remediação ativa ou garantia de conclusão até o fim da janela.
- Novo executor, state manager, engine de política ou linguagem de workflows.

## 9. Referência de mercado

- [Burrito — Sync Windows](https://docs.burrito.tf/latest/user-guide/sync-windows/): inspiração para allow/deny temporais. O IaC Stack propõe escopo deliberadamente menor: autorizar temporalmente **apenas correção de drift detectado no ciclo periódico**, não todo apply.

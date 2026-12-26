# RFC-007 — Tekton como segundo motor de execução

- **Status histórico:** a v0.6.0 disponibilizou o adapter experimental. A [RFC 010](rfc-010-tekton-task-roles.md) estende a identificação dos produtores na candidata v0.7. As restrições de grafo a seguir descrevem o perfil literal original.
- **Decisão de desenho (23/12/2026):** priorizar `tekton.dev/v1beta1 CustomRun` para aprovação humana sem pod ocioso, com reconciliador específico do adapter e a aprovação IaC Stack como fonte única de verdade. A viabilidade e a compatibilidade dessa integração ainda precisam ser provadas.
- **Baseline:** IaC Stack Controller v0.5.0 (Argo Workflows).
- **Objetivo:** oferecer Tekton Pipelines como segundo executor opcional, preservando o contrato de execução, as responsabilidades do controller e a experiência operacional.
- **Dependências:** [contrato de execução](../iacstack-execution-contract.md), [CLI](../iacstack-execution-cli.md), [aprovação gerenciada](../managed-approval.md), [RFC-001](rfc-001-iac-policy-gate-integration.md), [RFC-003](rfc-003-ondemand-overrides.md), [RFC-005](rfc-005-change-windows.md); [RFC-004](rfc-004-backstage-integration.md) e [RFC-006](rfc-006-mcp-integration.md) são consumidores, não pré-requisitos de runtime. A data e versão de entrega dependem da qualificação; RFC-005 permanece independente.

## Decisões da implementação conjunta

A origem desta revisão é o documento de decisão [7f3577e do draft #140](https://github.com/iacstack/iac-stack-controller/blob/7f3577e305b8647c95e37f0dbbe65529189c03c3/docs/design/rfc-007-tekton-engine.md). Ver [contrato da branch](rfc-005-007-development.md) e [exemplos de instalação e operação](../../examples/tekton/README.md). As decisões a seguir refinam a proposta original. Os critérios T01–T12 permanecem pendentes.

- Cada alias Tekton fixa namespace ou namespaceMode, conta de serviço, nome e SHA-256 da spec admitida de Pipeline. O adapter confere o digest e envia uma cópia inline a cada PipelineRun. O perfil é deliberadamente restrito a plan, approval opcional e apply, com Tasks normais inline. Recusa matriz, retries mutáveis e finally. A plataforma controla as imagens por digest e a imutabilidade das definições. O exemplo local usa tags exclusivas de laboratório.
- O controller observa TaskRuns intermediárias por childReferences, referência controladora e UID real. Guarda os UIDs por função, exige Succeeded da Task de plano, sinal estrito, resolução compatível e prova da entrega antes de autorizar. Sucesso do PipelineRun sem Verified após claim não confirma alteração. Não há DSL, instalador de motores ou integração obrigatória com Dashboard ou Results.
- O reconciliador de CustomRun v1beta1 está no mesmo manager. Confere o tipo sem nome `iacstack.io/v1alpha1 IaCStackApprovalGate`, o filho legítimo, o plano e a tentativa. Publica Unknown, trata cancelamento e prazo, e recebe a decisão através de ApprovalEngine. Somente o IaCStackApproval válido reservado pelo controller entrega Approve ou Reject. O status usa UID e resourceVersion. A autorização revalida o registro e o plano antes de aceitar o claim técnico. Não há serviço de aprovação adicional.
- A revisão privada usa um Secret imutável limitado a 512 KiB com nome derivado da execução, UID, digest e planID verificados pela CLI. Não colocar state, credenciais ou plano binário no Secret de revisão ou nos Results. O runner de referência Day-2 reproduz a operação determinística e confere o digest sem reservar PVC. Terraform/OpenTofu mantém o plano binário num PVC por tentativa e pode manter um affinity assistant do Tekton. O controller não lê Secrets. O controle de disponibilidade da revisão é feito pela CLI do revisor e pela política de acesso e retenção da plataforma.
- O smoke local observou uma aprovação sem pods em execução com o perfil Day-2 e o fluxo de retry até Verified. O perfil Terraform foi apenas admitido em dry-run no servidor. Persistem lacunas de retenção, limites de clock, auditoria e homologação da matriz. Não declarar equivalência produtiva.

## 1. Contexto e proposta

O IaC Stack reconcilia intenções declarativas, resolve dependências, agenda tentativas, mantém exclusividade, autoriza a alteração, acompanha o resultado e publica status. O motor executa a pipeline confiável definida pelo time de plataforma. Terraform, OpenTofu, Ansible e scripts continuam responsáveis por suas operações.

O código já expõe `execution.Engine` (Snapshot, Validate, Create, Get, Cancel), `ApprovalEngine`, tipos Request, Run, Progress, Result, Authorization e o registro de aliases. O reconciler opera sobre esse contrato, mas o bootstrap, configuração, watches, permissões, observação de artefatos/CLI e entrega da aprovação possuem dependências específicas do Argo. Logo, não basta trocar o manifesto de uma pipeline. A integração deve isolar essas dependências e preservar a semântica, não tentar reproduzir toda a API do Argo.

```text
GitOps / kubectl / Backstage / MCP
             |
          IaCStack + pedidos + decisões humanas
             |
          Controller (contrato, status, autorização, claim)
             |
          Registro de aliases autorizados
          /                               \
     Argo adapter                    Tekton adapter
          |                               |
    WorkflowTemplate                   Pipeline
    Workflow + nodes              PipelineRun + TaskRuns
          |                               |
       Runners                     mesmos runners/scripts
          \                               /
            módulos, state, APIs, evidências

     Prometheus / Grafana <- status e métricas normalizados
```

Argo continua o default, com suporte à instalação Argo-only. Tekton-only exige somente Tekton Pipelines e CRDs correspondentes; mixed mode é opt-in. O controller não instala nem administra o ciclo de vida de nenhum motor. Tekton Dashboard, Triggers, Results, Chains e Manual Approval Gate não serão pré-requisitos. O motor é uma propriedade do alias autorizado, não uma seleção arbitrária de recurso feita pelo solicitante.

## 2. Configuração e compatibilidade

Exemplo **ilustrativo, schema a definir**, não configuração utilizável na v0.5.0:

```yaml
defaultWorkflow: governed-argo
workflows:
  - name: governed-argo
    engine: argo
    # configuração atual de namespace, templateRef, SA e parâmetros
  - name: governed-tekton
    engine: tekton
    # namespace/namespaceMode, pipelineRef, SA, workspace
    # mapeamento explícito de Tasks/resultados do contrato
```

`spec.workflowRef.name` permanece a referência à integração. O default dos aliases existentes sem engine é Argo. Preserve o significado dos nomes, snapshots legados, campos JSON e códigos de saída; a identidade nativa adicional (engine, GVK, namespace, nome, UID) deve ser aditiva. O snapshot de cada tentativa congela motor, integração autorizada, pipeline/template, parâmetros, destinos, conta de serviço e identidade da execução; uma alteração de alias não pode redirecionar uma tentativa ativa. A identidade Kubernetes é verificada pelo UID e referências reais, não apenas nomes/labels. Mudanças de template/Task, resolver ou workspace não podem substituir o plano ativo. Fixar definições e artefatos imutáveis por tentativa, com referências versionadas ou digest; rejeitar resoluções inesperadas. Não assumir imutabilidade de um objeto apenas porque tem o mesmo nome.

Registrar factories/configurações, watchers e RBAC por motor. O manager deve iniciar sem CRDs Argo em Tekton-only (e vice-versa). O chart não muda os defaults vigentes de réplicas/watchAllNamespaces. Respeitar namespace fixo ou stack-local, allowlists, compatibilidade com instalações anteriores e políticas de admissão. A CLI e clientes não podem interpretar um PipelineRun como Workflow ou tentar fallback silencioso. Onde não há capability de histórico/artefato, indicar ausência real, permissão negada ou motor incompatível separadamente.

## 3. Diferenças a resolver

| Tema | Argo atual | Tekton proposto |
| --- | --- | --- |
| Execução e observação | WorkflowTemplate / Workflow, status nodes | PipelineRef + PipelineRun; TaskRun e childReferences verificados |
| Comunicação | Parâmetros globais durante execução | Results de Tasks concluídas para sinais intermediários; resultado terminal também validado |
| Aprovação | Suspend node, entrega CAS pelo adapter | CustomRun de aprovação, reconciliado pelo adapter via protocolo nativo; nenhuma Task/pod de espera por aprovação |
| Artefatos | Artifacts/Argo Server, identidade por nó | Workspace isolado para dados transitórios e armazenamento privado com referência e digest; leitura autenticada via adapter |
| Cancelamento | Shutdown observado no Workflow | PipelineRun cancellation; não cancelar mutação iniciada; restringir finally a cleanup seguro |
| Retry | Tentativa do controller | Desabilitar retry nativo de etapas mutáveis e do gate/claim crítico; controller é autoridade de retry |
| UI | Argo opcional para diagnóstico nativo | Tekton Dashboard opcional; experiência IaC Stack não depende dele |

### 3.1 Sinais durante execução

Os mesmos envelopes JSON de `executionBinding`, `executionProgress`, `authorizationRequest`, `executionResult` e `approvalRequest` permanecem válidos. O contrato limita outputs a 4 KiB e recusa duplicatas, envelopes incorretos e identidade divergente. Tekton transporta Results por Task; não depender de PipelineRun results finais para sinais que precisam autorizar uma Task posterior. O adapter observa TaskRuns concluídos que são filhos do PipelineRun verificado, associados à Task autorizada, identidade/UID do pai, tentativa e digest do intent; validar ordem causal e parâmetros. Um resultado intermediário confiável não pode ser substituído por outra Task nem por pipeline externa. Watches de TaskRun e PipelineRun devem levar ao mesmo stack. Falta transitória de sinal não significa execução bem-sucedida; result ausente/contraditório em run terminal bloqueia como contrato inválido. Mapear condições/reasons nativos para phases comuns e preservar diagnóstico sem vazar dados sensíveis. Applying vem somente do claim existente, não do estado Running.

Ponto de prova: publicar binding, progresso e solicitação de aprovação/autorização em Tasks curtas e concluídas **antes** do CustomRun de aprovação ou da Task mutável. A Task de apply espera autorização e usa CAS, não presume que o sucesso da Task de política ou aprovação habilita a escrita. Results têm limites por Task/Step e overhead; mantenha sinais compactos, abaixo dos limites nativos verificados, não aumente flags globais no cluster do consumidor. O plano, state e segredos jamais são Results.

### 3.2 Aprovação humana e claim técnico (risco prioritário)

**Desenho preferencial:** CustomRun v1beta1 para representar a espera humana, sem pod por aprovação. O Tekton cria o CustomRun referente ao tipo de Custom Task do IaC Stack; um reconciliador especializado registra o resultado pelo protocolo documentado, respeitando timeout e cancelamento. Avaliar registrá-lo no mesmo manager/binário, dentro do adapter Tekton, com responsabilidade e permissões isoladas; nenhum serviço adicional obrigatório no desenho preferencial. Esse reconciliador não é um segundo sistema de aprovação. Não conceder ao runner patch de PipelineRun/TaskRun/CustomRun status; apenas a identidade reconciliadora autorizada pode atualizar o status do seu CustomRun legítimo, com CAS de UID/resourceVersion, tipo, controle de ownership e checagem da tentativa. A aprovação permanece `IaCStackApproval`, com RBAC do humano e validações do controller. A entrega deve ser baseada exclusivamente na decisão aceita e vinculada pelo controller. Aproveitar reserva existente; se necessário, projetar um envelope controller-owned aditivo, imutável por tentativa e com entrega idempotente. O segredo/token técnico não é a decisão humana. A Custom Task pode ter uma referência tipada/definição embutida se a versão homologada permitir; não supor necessidade de novo CRD de aprovação.

1. Plan/Policy Task publica plano imutável, hash, resultado da política (Allow/RequireApproval/Deny), binding e `approvalRequest` quando necessário.
2. Adapter identifica o CustomRun do tipo autorizado e artefato exato em filho legítimo, UID do PipelineRun, UID do gate, stack UID, geração, intentHash, planID, required fields e expiresAt; usa ownerReferences/childReferences, parâmetros congelados e identidade nativa, não labels isolados. Nenhuma decisão sem gate atual verificado.
3. A CLI/Backstage cria o mesmo `IaCStackApproval` permitido pela API. Controller valida RBAC, reserva decisão e mantém UID do registro; substituição/expiração/cancelamento falham de modo fechado.
4. O reconciliador do CustomRun verifica a decisão aceita pelo controller, identidade, UID do registro e prazo; grava a condição terminal e os resultados da etapa no status do próprio CustomRun, segundo o contrato nativo. Tekton prossegue apenas com conclusão positiva; Reject/timeout/objeto ausente/erro jamais executam Apply. A evidência deve ligar decisão, gate, planID/digest e timestamp controller-owned de entrega. Testar idempotência, CAS, clock skew, restart e corridas entre cancelamento/expiração/decisão. Aprovação não é autorização técnica.
5. O adapter só expõe AuthorizationRequested quando binding, evidência da aprovação (se exigida), digest do plano e solicitação técnica corresponderem ao intento vigente. O controller autoriza e o runner usa o **UID real do PipelineRun**, identidade congelada e CAS para registrar o claim imediatamente antes do ato mutável. Nenhuma alteração se claim não for aceito. O controller revalida suspensão, dependências, pedido, geração, cancelamento, janela de drift da RFC-005 (quando disponível) e autorização vigente; lease/claim não substitui lock do backend.

CustomRun é o mecanismo extensível documentado pelo Tekton, inclusive para o caso de aprovações manuais. A implementação específica desta branch ainda requer homologação. Usar eventos Kubernetes, fila de trabalho limitada, deadlines e requeue apenas quando necessário, sem polling por pod, preservando cancelamento nativo, status, retries críticos desabilitados e fail-closed. Uma Task/pod de espera poderá servir somente para comparação no spike, não como desenho de produção nem fallback automático. O Tekton Operator documenta Manual Approval Gate opcional; é referência de arquitetura, não dependência ou segunda fonte de decisão. O contrato de aprovação deve continuar único. A política continua na pipeline confiável, e o controller não vira motor de políticas.

### 3.3 Plano, artifacts e credenciais

Tasks não compartilham filesystem automaticamente; definir Workspace por tentativa ou transporte explícito para intercâmbio. Cada tentativa congela o plano aprovado, dataset/inputs, versão, backend, target e conta de execução. Nenhum plano de outra tentativa é reutilizável. Isolamento entre stacks, tenants e tentativas; storage privado, acesso de leitura dos revisores separado do runner, retenção/limpeza e digest verificado antes de apply. A referência carrega identidade/digest/locator restrito, não dados, URL arbitrária ou segredo; política de storage e identidade nativa do ambiente (Workload Identity) permanece configurada pelo time de plataforma. Testar troca/adulteração dos bytes, credenciais expiradas, artefato removido e tentativa de path traversal; não entregar URL pública por conveniência. Se não houver referência inequívoca e acesso autorizado, a CLI falha de forma explícita; nunca aprovar com plano não disponível ao revisor.

Os comandos `kubectl iacstack status/steps/logs/plan/artifacts` permanecem o ponto de operação. Extrair interface normalizada de consulta de etapas, logs e evidências; Argo atual continua com o backend existente, Tekton usa TaskRun/pod e armazenamento privado definido na integração. Não fazer proxy de endpoints arbitrários. Respeitar autorização do usuário, identidade do executor e limites de saída; nenhum token de workload exposto. Projetar link explícito engine/GVK para Backstage/MCP; estes não ganham direito de aprovar ou alterar pipelines. Prometheus/Grafana usam labels/control plane comuns; métrica engine opcional de cardinalidade limitada. Histórico além da retenção nativa é capability, não estado inventado; Tekton Results pode ser integrado posteriormente.

### 3.4 Cancelamento, falhas, retry e consistência

O adapter só termina a sua execução comprovada, com precondições de UID/resourceVersion e sem sobrescrever alterações concorrentes. Antes de claim, revogar autorização como hoje; depois de claim, observar conclusão e impedir segunda alteração, mesmo se engine reiniciar, PipelineRun desaparecer, intenção mudar ou o prazo de drift expirar. Sem handshake autorizado, manter as regras conservadoras atuais; nunca inferir que uma mutação não ocorreu. Configurar timeouts de Pipeline/Tasks para não cancelar silenciosamente um apply longo; qualquer interrupção externa pós-claim torna o resultado incerto e exige diagnóstico, sem assumir rollback. Desabilitar retry nativo nas Tasks com side effects, no claim e no gate; reexecuções não podem repetir uma mutação, inclusive após falha transitória/timeout. Restringir finally a verificação/limpeza não mutável (sem apply/destroy/retry); falhas terminais e cancelamentos não publicam Verified. Retry do controller preserva snapshot, motivo, origem e governança, passa pelo claim e revalida plano conforme RFC-005; não habilitar API de retry delegável antes da RFC-005. Flood de requests ou conflitos não inicia PipelineRun paralelo para o mesmo CR; stacks independentes podem progredir. Preservar semântica de Apply/Destroy/Retain, Continuous/OnDemand e drift sem mudanças.

## 4. Escopo da primeira entrega

- Reutilizar contratos, binários auxiliares e scripts de referência. Não criar uma DSL ou builder de workflow, não portar toda a interface do Tekton/Argo e não misturar CI de aplicação com reconciliação do IaC Stack.
- Pipeline de referência Terraform/OpenTofu (direta e governada, com Allow/RequireApproval/Deny); fluxo Day-2 OnDemand com parâmetros permitidos (Ansible ou script). Mínimo consistente com os recursos já publicados: criação, alteração, drift, no-op, destroy, suspender, dependência e retry/reconciliação do controller.
- Opt-in de instalação por Helm, exemplos Kubernetes agnósticos; referências dos pré-requisitos e links oficiais. Preservar compatibilidade de CRDs e CLI; se houver necessidade de alteração aditiva no schema/status, registrar proposta e testes de compatibilidade.
- Não exigir migração de usuários Argo, instalar ambos implicitamente, depender de recursos alpha/flags globais ou chamar interfaces nativas para contornar RBAC.

## 5. Plano e critérios de aceite (todos pendentes)

Fase A — spike de viabilidade com Tekton estável: publicação intermediária, gate de espera, artefato e claim seguro; decidir transporte definitivo e documentar trade-offs. Se não for possível demonstrar segurança equivalente, limitar implementação a pesquisa e não anunciar suporte. Fase B — refatoração mínima de interfaces/configuração, adapter e referência, sem regressões de Argo. Fase C — CLI/evidências, Helm, docs, compatibilidade Backstage/MCP e homologação. Rodar cenários em Kind isolado sem despesas AWS; homologação externa é etapa separada.

| ID | Evidência exigida |
| --- | --- |
| T01 | Argo-only, Tekton-only sem Argo e mixed opt-in; instalação/upgrade v0.5.0 sem alterar CRs/snapshots atuais. |
| T02 | Aliases autorizados e isolamento por namespace/SA; ausência de CRD opcional não impede boot; alteração de alias ativo falha fechada. |
| T03 | Terraform e OpenTofu: plan/apply/no-op/drift/destroy, binding imutável, mesmo status/CLI de Argo. |
| T04 | Allow/RequireApproval/Deny, decisão humana válida e rejeição, expiração e restart; tampering, duplicata e troca de UID/plano; Apply jamais começa sem governança/claim. |
| T05 | Resultados intermediários observáveis antes de Apply, limites de results, sinais falsos/ausentes/contraditórios; sucesso nativo sem Verified bloqueia. |
| T06 | Cancelamento e corrida claim vs. cancelamento, engine/Pod/PipelineRun desaparecido ou recriado, sem dupla mutação ou false positive. |
| T07 | Retry/timeout/erro pós-claim sem replay nativo; retry manual apenas se RFC-005 disponível; mudança de intenção e snapshots preservados. |
| T08 | Continuous, Cron, API/ReconcileRequest, OnDemand com overrides e dependências; rejeição de parâmetros não permitidos; janela de drift quando disponível, sem restringir apply inicial. |
| T09 | Plano, logs e steps com identidade, RBAC, artefatos privados, substituição e retenção; sem secrets/status sensível, nenhum fetch arbitrário. |
| T10 | Dois motores simultâneos, exclusividade por stack, namespaces/squads, restart/HA, carga de 30 e 100 aprovações pendentes; demonstrar zero pods de espera por gate, medir requests e memória/CPU/latência do reconciliador e objetos em espera; medir eventual retenção de workspace/PVC. |
| T11 | Grafana/Prometheus permanecem válidos, status/JSON e clientes Backstage/MCP compatíveis; capacidades indisponíveis explícitas. |
| T12 | Regressão completa do Argo, homologação dos cenários aplicáveis da v0.5.0 e novos casos Tekton; documentação e upgrade/rollback, release notes com escopo real, sem alegação de EKS/produção sem evidência. |

## 6. Questões abertas para discussão

- CustomRun sem pod é a decisão preferencial. Comprovar a integração com reconciliador específico no mesmo manager, RBAC e protocolo de conclusão/cancelamento/timeout. Medir carga e assegurar que nenhuma espera humana reserva um pod por aprovação. A Task de espera é somente uma alternativa de comparação em laboratório; não promover sem nova decisão.
- Como registrar evidência de entrega controller-owned e consumo de aprovação de maneira imutável, mantendo compatibilidade com `ApprovalEngine`.
- Fixação confiável da Pipeline/Task efetivamente executada e mecanismo portátil de resultado intermediário. Se o máximo de results impedir equivalência, reduzir payload de transporte sem enfraquecer o contrato ou projetar canal explicitamente validado.
- Backend de artefato privado portável, autenticação do revisor e proteção contra troca de plano; selecionar implementação de referência sem dependência cloud obrigatória.
- Prazo de suporte, matriz de versões Tekton/Kubernetes e postura diante de GC, timeouts e engine upgrades.
- A RFC é independente da 005. Argo segue motor produtivo de referência; não bloquear v1.0 por segundo motor sem decisão de roadmap, e não anunciar Tekton suportado sem todos os critérios de segurança/qualificação.

## 7. Referências

- [Tekton PipelineRun](https://tekton.dev/docs/pipelines/pipelineruns/)
- [Tekton TaskRun](https://tekton.dev/docs/pipelines/taskruns/)
- [Tekton Pipelines / Custom Tasks e Approvals](https://tekton.dev/docs/pipelines/pipelines/#known-custom-tasks)
- [Tekton CustomRuns — protocolo do reconciliador](https://tekton.dev/docs/pipelines/customruns/)
- [Tekton Tasks e Results](https://tekton.dev/docs/pipelines/tasks/)
- [Limites de resultados e opções de configuração](https://tekton.dev/docs/pipelines/additional-configs/)
- [Tekton Dashboard](https://tekton.dev/docs/dashboard/)
- [Manual Approval Gate opcional](https://tekton.dev/docs/operator/manualapprovalgate/)
- [Tekton Results para histórico](https://tekton.dev/docs/results/)

## Complemento de desenvolvimento das RFCs 005 e 008

O adapter publica a aprovação pendente somente depois de o CustomRun identificado confirmar a inicialização. Uma resposta incompleta durante a criação ainda não é um gate utilizável. Os bytes sanitizados do preview são vinculados ao UID da execução, plano e TaskRun produtor. A CLI verifica o UID do Secret imutável, conteúdo, proprietário do TaskRun e CustomRun antes da aprovação. Veja o [contrato](../managed-approval.md). O alias pode fixar `contract.reviewDigest`. A [checagem separada](rfc-008-dependency-impact.md) usa uma PipelineRun inline com uma única TaskRun isolada e não tem o protocolo de mutação da pipeline de apply. O perfil de check precisa de qualificação independente, inclusive montagem de volumes e credenciais injetadas pela instalação do Tekton.

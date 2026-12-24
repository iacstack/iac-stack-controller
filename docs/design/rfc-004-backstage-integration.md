# RFC-004 — IaC Stack for Backstage: catálogo, autosserviço e operação

- **Status:** Proposta para implementação e homologação. Não representa funcionalidade publicada.
- **Roadmap:** Q1 2027, experiência de plataforma / adoção. Primeira entrega pública do plugin inclui leitura **e** ações autorizadas; os marcos internos não constituem releases independentes.
- **Baseline:** IaC Stack v0.5.0 publicada, incluindo RFC-002/003. O plugin exige uma versão efetivamente publicada e compatível para cada capacidade.
- **Relacionados:** [roadmap](../product-roadmap.md), [arquitetura](../architecture.md), [contrato de execução](../iacstack-execution-contract.md), [aprovação gerenciada](../managed-approval.md), [gatilhos](../reconciliation-triggers.md), [contrato de pedidos individuais](../run-request-api.md), [frota](../fleet-overview.md), [RFC-001](rfc-001-iac-policy-gate-integration.md), [RFC-002](rfc-002-observability-grafana.md), [RFC-003](rfc-003-ondemand-overrides.md).

## 1. Contexto e objetivo

IaC Stack Controller padroniza como infraestrutura e operações Day 2 são solicitadas, orquestradas e acompanhadas via Kubernetes API. A CLI oferece diagnóstico e operação e Grafana oferece observabilidade opcional. Uma equipe de plataforma, entretanto, precisa oferecer serviços para squads que não dominam Kubernetes, Terraform ou Argo Workflows; e operadores precisam de uma única experiência gráfica para entender e agir sobre uma frota.

O plugin oficial deve preencher essa lacuna: Backstage torna-se a interface gráfica de autosserviço e operação do IaC Stack, sem virar dependência obrigatória do controller. O portal é a porta de entrada para o humano; a API Kubernetes continua sendo o contrato de infraestrutura. A interface inclui os dois lados na primeira entrega: solicitar uma capacidade (inclusive um blueprint composto) e operar o que já existe, com autorização, diagnóstico e rastreabilidade. Não entregar apenas um dashboard de leitura.

**Resultado esperado:** uma squad solicita uma EC2 ou um banco por formulário, acompanha aprovação e provisionamento, encontra sua infraestrutura e solicita uma automação Day 2. Um operador vê o que precisa de atenção, revisa o plano e aprova ou rejeita quando tem permissão. O operador também pode consultar as execuções anteriores disponíveis e navegar visualmente pelas dependências entre stacks. Nenhum precisa abrir o Argo para esse percurso padrão. Um arquiteto mantém liberdade para criar seus próprios workflows e políticas.

## 2. Princípios e limites

1. API-first: Backstage é cliente dos contratos existentes, não um segundo controller.
2. Intenção declarativa e versionada: criação e alteração durável por PR/GitOps no Golden Path oficial. Operação pontual pela API existente; jamais editar a spec para forçar uma execução.
3. Governança preservada: solicitação, política, aprovação humana, autorização técnica, claim e resultado são fatos distintos.
4. Agnóstico ao motor: Terraform/OpenTofu, Ansible, scripts e CLIs; não exigir novos módulos, backend de state ou mudanças no workflow por usar o portal.
5. Instalação opt-in e independente da release do controller. Sem banco de infraestrutura, novo CRD de catálogo ou servidor HTTP obrigatório no controller.
6. Transparência: dados do Kubernetes e do workflow, sem inferir sucesso, ausência de drift, autoria ou histórico quando o contrato não comprovar.
7. Experiência simples por padrão; habilitação avançada e segurança em guias separados. Adaptar a organizações sem fork do plugin.
8. Não alterar contrato do controller para adequar a UI. Lacunas comprovadas geram issues/RFCs aditivas separadas.

## 3. Personas e jornadas

| Persona | Valor | Ações típicas (sujeitas a autorização real) |
| --- | --- | --- |
| Desenvolvedor / squad | Consumir serviços e acompanhar entregas sem dominar a esteira | Escolher template, preencher dados, solicitar PR, consultar recursos vinculados, solicitar execução Day 2 permitida |
| Operador de infraestrutura | Resolver pendências com uma visão unificada | Filtrar drift/falhas, consultar status, passos, logs e artefatos permitidos, solicitar reconciliação, criar execução individual, acionar recuperação suportada |
| Aprovador | Tomar decisão de negócio informada | Revisar plano e política da tentativa correta, informar campos exigidos (por exemplo CHG), aprovar/rejeitar |
| Platform Engineer | Oferecer capacidades e padrões seguros | Versionar módulos, WorkflowTemplates, catálogo, blueprints, perfis de governança, GitOps e RBAC; instalar/conectar o plugin |
| Auditor | Consultar evidência disponível | Ver contexto, decisão, resultado e referência do registro de auditoria, sem permissão de escrita por padrão |

Papéis são exemplos para configuração organizacional, não perfis fixos ou autoatribuídos. Uma pessoa pode acumular papéis conforme política; não se presume que o solicitante possa aprovar a própria mudança. Identidade e ownership do catálogo não são automaticamente autorização.

## 4. Arquitetura e responsabilidades

```mermaid
flowchart LR
    U[Squads / operadores / aprovadores] --> P[Backstage: IaC Stack UI]
    P --> B[Backend IaC Stack + permission framework]
    P --> S[Software Catalog / Scaffolder]
    S --> G[Git: PR + revisão]
    G --> CD[Argo CD / GitOps]
    CD --> K[Kubernetes API: IaCStack]
    B --> K
    B --> R[Kubernetes API: pedidos / decisões]
    R --> C[IaC Stack Controller]
    K --> C
    C --> A[Argo Workflows]
    A --> T[Terraform / OpenTofu / Ansible / CLI]
    A --> PG[Policy Gate opcional]
    A --> AR[Artefatos privados autorizados]
    A --> K
    B --> AR
    C --> M[Prometheus / Grafana opcional]
```

| Componente | Responsabilidade |
| --- | --- |
| Software Catalog | Entidades, domínios, sistemas, ownership, referências, descoberta |
| Software Templates / Scaffolder | Formulários, renderização de manifests, criação de PR e acompanhamento da tarefa |
| Plugin frontend | Navegação, filtros, estado e feedback, detalhe, revisão e comandos de negócio; não recebe credenciais de cluster |
| Plugin backend | Autenticar e autorizar cada operação, ler e projetar contratos, rotear a clusters configurados, produzir pedidos/decisões suportados, proteger artefatos |
| Git / Argo CD | Fonte de verdade da intenção durável e sincronização declarativa; aprovação Git não equivale a autorização técnica do apply |
| Kubernetes | API, RBAC, objetos, precondições e auditoria |
| IaC Stack Controller | Exclusividade, dependências, reconciliação, admissão de pedidos, autorização e claim, status e resultado |
| Argo Workflows / executor | Executar os passos; resolver fonte/target, state, política, autorização, apply e verificação |
| Policy Gate | Avaliar o plano e produzir decisão/evidência; não aprovar nem executar |
| Prometheus / Grafana | Histórico de métricas, diagnóstico agregado e alertas; nunca executam ou aprovam |

O backend pode consumir a API de Kubernetes com cliente tipado em TypeScript, reproduzindo as projeções documentadas com fixtures compartilhadas da CLI. Não executar shell / kubectl via interpolação de strings, expor proxy genérico ou reimplementar um controlador. Para detalhes do executor, usar somente APIs de leitura compatíveis e vinculadas à tentativa, sem criar, patchar ou resumir Workflows diretamente. Não criar uma dependência obrigatória do plugin Kubernetes padrão do Backstage: ele pode coexistir.

### 4.1 Pacotes e instalação

Proposta inicial: manter RFC, contratos, exemplos e matriz de compatibilidade no repositório central; implementar o plugin TypeScript em workspace próprio (preferencialmente repositório dedicado `iacstack/backstage-plugin-iacstack`, nome a confirmar) com versionamento e pipelines independentes. Pacotes com frontend, backend, tipos/contratos comuns e módulo de integração Scaffolder somente se necessário. Nomes públicos, registry e versões de Backstage serão fixados na implementação após validar APIs estáveis. Não depender de forks do Backstage. Usar a arquitetura de frontend/backend suportada pela versão documentada e testada.

O instalador inclui pacotes no Backstage existente, registra página e aba de entidade e configura backend, autenticação, permissões e clusters. Instala exemplos individualmente, não cria credenciais cloud, cluster, bucket de artefatos, Argo, Grafana ou controller automaticamente. O quickstart local disponibiliza app Backstage de demonstração separado; não deve ser necessário para integrar em um portal existente.

## 5. Experiência gráfica (primeira entrega)

### 5.1 Home / Infrastructure

- Cards com total observado, saudáveis, em execução, fila/espera, aguardando aprovação, bloqueadas, falhas, drift e Idle/OnDemand, com contagem, filtros e drilldown.
- Tabela com cluster lógico, namespace, stack, domínio/serviço, ambiente, workflow (alias e identidade quando conhecida), modo, estado e reason, drift, última checagem/execução conhecida, aprovação atual quando existente.
- Busca por nome; filtros de cluster, namespace, domínio, ambiente, estado, drift, aprovação e labels autorizadas. Lista paginada, limite de consulta e atualização manual/automática com indicador de atualização.
- Drift é dimensão independente de estado. Não contar uma stack duas vezes no total; cards podem sobrepor-se. Ausência de campo não é Up to date; distinguir não observado, sem drift reportado, drift detectado e desatualizado. Idle OnDemand não equivale a Healthy/Verified.
- Acesso parcial, API indisponível ou cluster desconectado aparece explicitamente; nunca mostrar zero como se fosse consulta bem-sucedida.
- Link de Grafana opcional, previamente configurado por ambiente; sem instalar, proxyar ou usar Grafana como condição de funcionamento. A interface é operacional; séries e alertas continuam no Grafana.

### 5.2 My infrastructure / catálogo

Na página de um sistema, componente ou domínio do Software Catalog, a aba **Infrastructure** lista stacks correspondentes e solicitações vinculadas. Uma página global atende operadores multi-equipe. Mapeamento configurável por referências de entidade/labels confiáveis, cluster e namespace; ownership e labels são contexto, não autorização. Nomes iguais em clusters/namespace diferentes não colidem: chave canônica inclui cluster lógico confiável + namespace + nome + UID. Identidade de tentativa inclui sequence/attempt, Workflow namespace/nome/UID e intent hash quando disponível.

Apresentar cards de capacidades publicados pela plataforma (EC2, storage, database, configuração de máquinas, etc.) com descrição, owner, versão, pré-requisitos, ambientes habilitados e documentação. Não apresentar toda capacidade a toda squad por padrão. Reutilizar Software Templates em vez de criar um catálogo paralelo.

### 5.3 Stack details

Visão geral: nome, domínio, origem declarada (repo/path/version), workflow registrado, modo Continuous/OnDemand, lifecycle, dependências, status, timestamps e razão. Exibir somente inputs de publicação autorizada; mascarar naturalmente dados sensíveis e nunca buscar Secret/state. Link para Git quando registrado e permitido; YAML de intenção sanitizado, opcionalmente copiável; sem editor de spec solto.

Aba **Execution**: tentativa atual, trigger (Git, periodic, reconcile request ou individual), fases, esperas (aprovação, dependência, outra tentativa, suspensão) e resultado. Mostrar steps em timeline/lista com status, duração e mensagens autorizadas do executor; não assumir que steps se chamam Plan ou Apply. Logs sob demanda, paginados/limitados, com autorização adicional. Artefatos visíveis mediante vínculo exato, política de publicação e acesso; renderização segura, download quando necessário. Atualizar quando a tentativa avançar; não misturar dados do Workflow anterior.

Aba **Governance**: decisão/razão de política vinculada ao Workflow UID, perfil/evidência quando disponível, revisão de plano e estado da aprovação gerenciada. `Allow` do Gate pode aparecer como `AutoApply` no contrato do controller; descrever sem trocar os significados. `Deny` não tem botão de override; RequireApproval não é autorização técnica. Native Argo suspension não equivale à aprovação gerenciada: indicar modo não suportado para decisão no portal e orientar template managed; não chamar resume como atalho.

Aba **Operations / Requests**: pedidos de reconciliação e runs individuais, estado, motivo, criação/aceite/início/fim conhecidos e vínculo com tentativa. Diferenciar solicitação recebida de aceita, executada, falha, rejeitada, bloqueada ou expirada. Histórico refere-se aos registros retidos; não prometer lista completa de todas as execuções passadas. Sem dados de execução, UI não fabrica histórico. Lista de dependências e links somente para objetos autorizados.

#### Histórico de execuções (primeira entrega)

Na aba **Execution history**, listar de forma cronológica as tentativas disponíveis, incluindo reconciliações automáticas, execuções individuais OnDemand e retries. Cada linha mostra início/fim e duração quando comprovados, gatilho, tentativa, revisão executada, resultado, motivo, decisão de política e vínculo com pedido/aprovação. Identidades de solicitante e aprovador somente quando comprovadas e autorizadas. Filtros por período, resultado e gatilho, paginação e link ao detalhe da tentativa com steps, logs e artefatos ainda retidos. Exemplo: mudança Git aplicada em 10:00, checagem sem mudanças às 12:00 e execução Day 2 rejeitada às 14:00. Distinguir execução de solicitação que não chegou a executar.

O backend correlaciona os registros disponíveis pelos identificadores de cluster, namespace, stack UID, tentativa e Workflow UID, sem confundir stacks recriadas, retries ou revisões diferentes. Usar registros de requests, approvals e execução retidos pelas APIs existentes e, quando disponível e autorizada, a fonte de histórico/arquivamento do Argo Workflows e os artefatos existentes. Configurar/documentar retenção e permissões; evidência ausente, expirada ou inacessível deve ser sinalizada. Não inventar histórico a partir de métricas ou armazenar logs, planos, state ou segredos em um banco próprio. Lacunas de contrato verificadas exigem proposta aditiva independente, não acoplamento a um novo banco no controller.

#### Topologia das stacks (primeira entrega)

Na aba **Topology**, oferecer grafo navegável das dependências declaradas em `spec.dependsOn`, com exemplo Network → EC2 → Ansible, incluindo ramificações (Network → Database). Nós representam IaCStacks, com nome, namespace, modo, status e indicadores de drift/aprovação/falha quando disponíveis; setas distinguem pré-requisitos e dependentes, com legenda clara. Clicar em nó autorizado abre o detalhe e histórico da stack. Mostrar motivo do bloqueio quando comprovado e permitir visão de um blueprint composto ou de um serviço/domínio; oferecer lista acessível de dependências como alternativa ao grafo.

Construir o grafo a partir da intenção e estado observados pela API Kubernetes, respeitando o escopo de `dependsOn` no mesmo namespace. Não inventar relações a partir de nomes, labels, ordem de execução ou outputs; não inferir transferência de outputs nem ler o state de Terraform/OpenTofu. Distinguir dependência ausente/inacessível quando a autorização permitir, sem vazar nomes ou detalhes de objetos ocultos; tratar ciclos/erros de resolução sem loop. Agrupamento por cluster/namespace não cria dependências entre clusters. O grafo é somente leitura, não executor nem editor de infraestrutura.

### 5.4 Inbox de aprovação e atenção

Lista autorizada de pendências de aprovação gerenciada, com filtro por domínio/ambiente, idade observada, prazo e decisão de política. Um aprovador revisa o artefato, confirma o ID do plano e a tentativa e preenche os campos realmente exigidos (ex.: CHG) antes de submeter sua decisão. Rejeição usa o contrato existente. O portal informa submissão, entrega e resultado separadamente: o botão não executa apply. Filtrar falhas/drift separadamente e direcionar ao detalhe. Proibida ação em massa de aprovação/rejeição na primeira entrega.

## 6. Autosserviço: Golden Paths

### 6.1 Fluxo de solicitação declarativa

1. A squad escolhe um Software Template aprovado (por exemplo EC2 governada).
2. Preenche somente os parâmetros de negócio: nome, ambiente habilitado, tamanho aprovado, tags requeridas, owner. Namespace, cluster, workflow, origem/pin, backend/state key e destinos são resolvidos por política confiável, não aceitos livremente.
3. Backstage valida schema, escopo, domínio, nome/colisão e apresenta resumo.
4. Scaffolder renderiza um CR IaCStack conforme a API suportada e abre um PR no repo GitOps autorizado usando a integração SCM configurada e a identidade corretamente atribuída; nunca merge direto em branch protegida. Rastrear task, URL do PR e referência esperada da stack.
5. Após revisão/merge, Argo CD sincroniza o CR. O portal pode mostrar PR aberto, merged, aguardando sync, stack observada e resultados; falta de integração com SCM/CD ou de evidência é Unknown, não sincronizada.
6. Controller agenda workflow; policy, approval, autorização e verificação são realizados normalmente.
7. Portal acompanha estado e referência de output publicável. Recursos/comandos não dependem do status da tarefa Scaffolder para representar sucesso da infraestrutura.

Criação em Git é o Golden Path padrão. A primeira entrega não oferece criação/patch/delete arbitrários de stack pela API. Alterações duráveis solicitadas por templates ou edição controlada em Git; desprovisionamento permanece fluxo GitOps/lifecycle autorizado e não um botão Destruir. Não escrever recursos em Git e API simultaneamente. O desenho funciona com módulos e backends existentes.

### 6.2 Exemplo de serviço individual

A plataforma disponibiliza `EC2 governada` apontando para workflow registrado, módulo versionado e categorias de tamanho. Para ensino, exemplo seguro local usa Terraform/OpenTofu com recursos locais e fixture de política; o exemplo AWS real é separado e requer sandbox, backend e identidade próprios. O CR identifica origem e inputs conforme referência atual, não introduz campos inventados. Uma segunda receita (storage ou RDS) mostra como trocar o módulo sem modificar o plugin.

### 6.3 Blueprint composto

Um Software Template `Ambiente de aplicação` gera múltiplos manifests em um único PR:

```text
infra/cartoes/uat/
    network.yaml
    ec2.yaml
    database.yaml
    configure-agent.yaml
```

Dependências `dependsOn` conforme contrato existente: network precede ec2/database; configuração Ansible depende da infraestrutura necessária. A passagem de outputs é mecanismo explícito do workflow (fonte e credencial autorizadas), nunca efeito presumido de dependsOn. Cada stack possui sua identidade, workflow, lifecycle, política e resultado. Não prometer atomicidade global ou rollback automático de uma capacidade composta; apresentar progresso por stack e dependências, inclusive falha parcial. Escrever CRs com nome determinístico e revisão Git para evitar duplicação. Nenhum novo CRD Blueprint é necessário. Templates e exemplos devem usar Golden Paths versionados e instaláveis, sem uma matriz de dezenas de variantes.

## 7. Ações operacionais — parte obrigatória da primeira entrega

| Ação | Contrato / comportamento |
| --- | --- |
| Solicitar reconciliação | Ler slot IaCStackReconcileRequest pré-criado e UID, incrementar sequence com precondição de concorrência. Sem payload, pode coalescer. Não cria slot para usuário nem altera spec. Não garante execução imediata ou que a tentativa termine. |
| Executar OnDemand / com parâmetros | Criar IaCStackRunRequest imutável, com nome/idempotency key, stack UID, generation, revisionAnnotation exata e overrides aprovados. Tanto modo OnDemand quanto Continuous somente se integração habilitada e elegível. |
| Solicitar retry | Usar mecanismo público de retry suportado pela versão e seu RBAC. Antes de exibir, validar semântica e precondições reais: retry da tentativa não é Run novo nem incremento fictício do slot. A [RFC-005](rfc-005-change-windows.md#9-retry-manual-seguro-e-delegável) propõe formalizar o mecanismo administrativo existente como contrato delegável; disponibilizar somente após sua publicação/qualificação; não patchar spec/status ou reexecutar Workflow diretamente. Nova tentativa de negócio é botão distinto. |
| Aprovar / rejeitar | Somente aprovação gerenciada. Capturar snapshot da stack e do plano, revisão real, Workflow UID/gate/plan ID, campos permitidos/TTL, criação imutável de IaCStackApproval conforme contrato. Adotar mesmo envelope/precondições do cliente oficial. |
| Inspecionar execução | Ler status e passos, logs, artefatos autorizados usando UID da tentativa. Ação sem mutação; nenhum acesso ao state, credenciais de runners ou arbitrariedade de endpoint. |

Não disponibilizar retry administrativo inseguro, force apply, destroy, suspend/resume direto do Argo, alteração de aprovação ou edição de status. Suspensão da stack é decisão declarativa controlada via Git, e não se confunde com OnDemand. Em legado sem managed approval, ações específicas ficam indisponíveis com explicação; usuário ainda vê diagnóstico. Qualquer ação habilitada continua sujeita ao controller, workflow e política.

### 7.1 Formulário OnDemand

Exemplo: `Security agent` para uma máquina cadastrada; usuário seleciona `instance_id` e `operation: install | verify`. Campos são derivados da definição autorizada/allowlist, exibidos de forma simples; sem campo de shell, workflowRef, código, backend, policy ou credencial. Validar enum, pattern, limites e autorização de alvo no backend, depois deixar controller e workflow validarem novamente. Um ID sintaticamente válido não comprova pertencimento ao domínio.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackRunRequest
metadata:
  name: request-unique-id
  namespace: day2-operations
spec:
  stackRef:
    name: security-agent
    uid: REPLACE_WITH_OBSERVED_UID
    generation: 1
    revisionAnnotation: ""
  runtimeOverrides:
    instance_id: local-a
    operation: verify
```

Ilustração do contrato, não manifesto pronto para copiar: backend obtém identidade e revisão reais a partir da consulta autorizada. Usa fieldValidation=Strict, mesmo nome para repetição de transporte, compara spec inteira em AlreadyExists, falha em conflito, não cria novo ID automaticamente. Cada evento intencional distinto usa novo pedido. Dados e limites do RFC-003 permanecem; pedido não implica autorização, não muda spec nem desativa governança.

### 7.2 Revisão e submissão segura

Plano A nunca autoriza plano B. Backend valida identidade observada de stack, execução, Workflow e gate antes de criar decisão, inclusive após nova leitura; se mudou, retorna conflito e pede nova revisão. Normalizar informações de política apenas se pertencentes à execução. O plano/artefato real é servido pela rota de leitura autorizada e verificado por vínculo e integridade do workflow; não renderizar conteúdo HTML ativo no mesmo origin. Política técnica e claim continuam ocorrendo após a aprovação. Não permitir operação "approve all", alteração do plano depois de aprovado ou substituir negativa do Gate.

### 7.3 Resposta e concorrência

Cada ação possui confirmação contextual (stack, ambiente, operação, alvo/inputs e impacto), chave de idempotência quando relevante, feedback de estado e atualização. Resposta HTTP/API bem-sucedida significa solicitação registrada, não mudança concluída. Em 409, 403, expiração, timeout ou retenção desconhecida, informar causa acionável, reconsultar e não reiniciar automaticamente. Não prometer exactly-once além das garantias documentadas do controller/workflow. No reconcile slot conciliar sequence com resourceVersion e não avançar cegamente após resposta perdida; mostrar aceite do UID/sequence, sem apropriar execução antiga.

## 8. API do plugin e modelo de dados

Backend privado do Backstage, interface específica e versionada; exemplos de rotas são desenho proposto, não APIs existentes:
- GET /v1/clusters e /v1/stacks?cluster=...&namespace=...&state=...&cursor=...
- GET /v1/clusters/:cluster/namespaces/:ns/stacks/:name (inclui UID, observedAt, dados sanitizados, condições de disponibilidade e capacidades)
- GET .../execution/steps, /logs, /artifacts e /approval/review: exigir contexto da tentativa e node ID conforme necessário
- GET .../requests, /requests/:name e /approvals (somente escopo permitido)
- GET .../executions?from=...&to=...&result=...&cursor=... e /executions/:attemptId (histórico autorizado vinculado à identidade exata da stack e tentativa; indicar retenção/disponibilidade)
- GET .../topology (nós e arestas autorizados do `dependsOn`; limites de profundidade/paginação e estado parcial explícito)
- POST .../reconcile, /runs, /retry e /decisions: contrato de operação estrito, precondições, permissão e idempotência
- Scaffolder nativo para seleção e execução de Software Templates, sem duplicar API de tarefas/SCM.

O frontend nunca envia endpoint, URL de artefato, credencial Kubernetes ou referência de Pod arbitrária. IDs de cluster mapeiam exclusivamente configurações do administrador. Backend obtém referências legítimas da stack e valida identidade e namespace antes de seguir. Erros padronizados: Unauthenticated, Forbidden, NotFound quando autorizada a descoberta, Conflict/Stale, Unsupported, InvalidInput, Unavailable/Timeout e Partial. Sem payload bruto de erro de provider. Diferenciar campo ausente, expirado, inacessível e não suportado, sem vazamento de existência para pessoa sem autorização. Resolver links apenas de hosts configurados; redigir registros/logs.

Tipagem e schema dos recursos clientes versionados com a API real. Reutilizar as regras de projeção das saídas JSON de `kubectl iacstack list/status/requests`, verificar paridade via fixtures douradas incluindo campos ausentes, antigos e desconhecidos. Não extrapolar contratos legados de execução; usar aliases de configuração atuais e campos JSON reais quando necessários. Sem cópia persistente do state; cache limitado a dados autorizados e particionado por identidade/escopo/cluster, TTL curto, invalidado após ação; nenhuma escrita baseada em cache. Backstage DB pode manter tarefas próprias, não novo sistema de estado operacional/auditoria de infraestrutura.

## 9. Identidade, autorização e segurança

O plugin **não** pode usar uma ServiceAccount cluster-admin como proxy de todas as squads. Permissão da UI não é barreira. Backend verifica identidade Backstage autenticada e aplica Permission Framework em todas as rotas, inclusive Scaffolder e chamadas diretas. Segundo nível: autorização Kubernetes efetiva para o mesmo usuário/escopo e operação. Usar identidade de usuário delegada ao cluster quando disponível; alternativa é impersonação restrita e revisada, com mapeamento confiável servidor-side de subject/group, nunca headers fornecidos pela UI. Proibir impersonação arbitrária, grupos privilegiados e fallback permissivo. Se o ambiente não oferecer uma forma comprovada de vincular a identidade ao escopo da ação, manter a capacidade desabilitada. O exemplo deve demonstrar um método end-to-end em Kind e documentar opções em produção; nenhuma promessa de adesão universal a todo provedor de identidade.

Permissões propostas (nomes definitivos com implementação): stack.read/list, execution.read, history.read, topology.read, log.read, artifact.read, reconcile.request, run.create/read, retry.request, approval.review, approval.decide, template.consume. Restrições condicionais por cluster/namespace/domínio e, quando exigido, stack/target. Não derivar direitos de labels fornecidas pelo usuário. Policy de Backstage e RBAC devem concordar; política ausente/indeterminada nega escrita. Operador não herda credenciais cloud ou IAM de workflow.

| Ação | Acesso Kubernetes/SCM mínimo a revisar |
| --- | --- |
| Listagem/status | list/get de IaCStacks nos namespaces autorizados, get de slot apenas quando necessário; nenhum acesso Argo por padrão |
| Reconcile | get stack e get/patch no slot existente autorizado (resourceNames) |
| Run individual | get da stack, create/get de pedidos no namespace; RBAC create não restringe stackRef, então impor autorização de alvo por namespace segregado ou admission/integração confiável testada |
| Aprovação | get stack, create IaCStackApproval no namespace; grupos isolados conforme contrato. Adicionalmente validar escopo da stack/decisão por integrações confiáveis; observar que create não é restringível por resourceNames |
| Logs/steps/artifacts | get de Workflow/Pods/logs apenas se necessário e scoped; acesso ao Argo Server em modo de autenticação compatível/artefato privado, sem credenciais diretas de storage do browser |
| Scaffolder | leitura de templates aprovados, PR apenas para destinos/pastas permitidos, sem merge automático nem escrita direta em main |

Limites reais do RBAC: labels não são autorização. Namespaces com múltiplos alvos e grupos incompatíveis exigem política de admissão ou isolamento adicional; não delegar create indiscriminado. Registrar identidade efetiva no audit log do Kubernetes e PR/tarefa no SCM com correlação não sensível. Não confiar em actor/approvedBy declarado pelo cliente. Não registrar valores confidenciais, tokens, plano integral, outputs secretos ou state. Artefatos de revisão devem ser sanitizados, privados, retidos pelo período apropriado e acessados por autorização; servir texto/JSON ou download seguro; HTML sob isolamento e CSP, sem scripts ativos. URLs pré-assinadas não persistidas nem expostas por padrão. Gerenciar CSRF de acordo com framework, autenticação/expiração, rate limits, validação de schema e tamanho máximo de requisição, escape de conteúdo de logs, timeouts e proteção contra path traversal/SSRF. Sem execução de comando shell arbitrário a partir da UI. Separar identidades de leitura, ações e Git; credenciais e configuração ficam no backend/secret management.

## 10. Topologias, escala e falhas

Primeira entrega suporta um cluster como quickstart e configuração de múltiplos clusters por IDs estáveis. Controller continua instalado por cluster controlado; a UI agrega visão, não reconcilia clusters.

- Centralizada: portal conecta ao cluster central, squads e domínios segregados; workflows podem provisionar alvos remotos conforme IAM definido pela plataforma. Exemplo GitOps hub/spoke com intenção no control cluster.
- Distribuída: portal conecta a clusters autorizados por domínio/conta; cada um com controller e execução próprios. Sem cross-cluster dependsOn implícito. Mesmo nome de stack em locais diferentes permanece distinto.

Usar fan-out limitado por cluster/namespace, listagem com paginação e filtros, deadlines, cache de curto prazo e backoff; nunca consulta de Pods/artefatos por stack para preencher frota. Mostrar estado de cada conexão e dados possivelmente obsoletos. Verificar 100 stacks de estados mistos (não implica 100 applies) e dois clusters Kind com nomes repetidos e isolação; acompanhar latência, taxa de chamadas, uso de memória, falha parcial e recuperação. Estabelecer budgets no desenho/testes (proposta: p95 <= 3s para 100 stacks em cluster local saudável, após warmup; publicar ambiente e medições, não garantia de produção). Detalhes pesados sob demanda; nenhum plano integral na lista.

## 11. Compatibilidade, configuração e distribuição

- Matriz explícita de versões do Backstage, Node, controller/CRDs, CLI/runner compatível e Argo, publicada quando verificada. A versão 1.0 do plugin tem seu próprio ciclo; não confundir versão de API ou estabilidade do controller.
- Descobrir capabilities com segurança: configuração + recursos/contratos realmente suportados. Não inferir suporte apenas porque CRD foi instalada. Versão incompatível bloqueia mutação; leitura parcial com indicação de campos ausentes.
- Configuração típica: identificadores de cluster e conector confiável, namespaces/escopos, referência de entidade, integração SCM/GitOps, origem de templates permitida, endpoint Argo e Grafana quando opt-in, timeout, limites, política de permissão. Secrets por referência server-side; não no repositório ou frontend.
- Instalação e upgrade da integração não recriam IaCStacks, não mudam backend/state key e não modificam aliases/templates existentes. Remover plugin não deve alterar infraestrutura.
- CI no workspace do plugin: lint, tipos, build/package, testes de componentes, backend, contrato, e2e e SCA; exemplos/demos versionados de acordo com licença e revisão do ecossistema no momento da publicação. Não alterar gates do controller.

## 12. Plano de trabalho (uma primeira entrega)

| Marco interno | Saída e critério |
| --- | --- |
| 1. Contratos e protótipo | Inventariar CLI/API atual; confirmar retry e approval; decidir mecanismo de identidade e pacotes; fixtures de estados; validar mapeamento de catálogo. Issues para lacunas reais, sem duplicar contrato. |
| 2. Leitura operacional | Frontend/backend, navegação e aba de entidade, frota, detalhe, histórico de execuções, grafo de dependências, logs e artefatos autorizados, gestão de conexão, teste multi-cluster/100 stacks. |
| 3. Catálogo & GitOps | Templates individual e composto, PR em repo demo, sync real, correlacionar resultados e domínio; Golden Path Terraform/OpenTofu + Gate e configuração/Day2. |
| 4. Ações | Reconcile slot, run individual e overrides, retry elegível, aprovação/rejeição com plano; autorização efetiva e auditoria; testes negativos. |
| 5. Homologação integrada | Kind com Backstage e Argo CD/Workflows; controller publicado/candidato identificável; testes por identidades reais de 2 squads, operador, aprovador; repetir fluxos aplicáveis AWS no Labs quando planejado. |
| 6. Distribuição/documentação | Build instalável, quickstart local e integração ao Backstage existente, docs EN/PT-BR, screenshots reais e demonstração, matriz e limitações. Primeira release pública reúne capacidades 2–4; não declarar V1 apenas por entregar leitura. |

O roadmap anterior separava piloto read-only e ações posteriores. Esta RFC redefine o escopo da primeira entrega pública do plugin para ambos; protótipos internos podem ser entregues incrementalmente sem divulgação como V1. Data alvo Q1, com gate independente da estabilidade do controller; não mascarar falhas ou adiar uma release estável do core por uma integração ainda não qualificada. Uma implementação que não possui ação segura não atende ao requisito correspondente; corrigir contrato de forma aditiva ou revisar explicitamente o escopo com mantenedores antes de lançar.

## 13. Homologação e critérios de aceite

Usar repositório central para contratos e testes do produto; `iacstack-labs` para evidências integradas. Fixar commits/releases, versões de templates, identidade, execução e resultados. Sem fixtures inventadas como resultado real. Suite mínima:

| ID | Cenário | Evidência de aceite |
| --- | --- | --- |
| B01 | Instalar plugin em Backstage de referência e existente | Home, navegação, aba de entidade, backend e diagnóstico acessíveis; controller funciona também sem portal |
| B02 | Squad A solicita capacidade individual | Formulário gera CR correto em PR, sem acesso cloud direto; merge autorizado → Argo CD → tentativa → resultado visível |
| B03 | Blueprint composto | Uma solicitação gera múltiplas stacks; dependências e outputs explícitos; progresso parcial/falha distinguíveis |
| B04 | Fleet e filters | 100 stacks reais em estados mistos; totais coerentes, filtros e drilldown; paridade CLI, stale/unknown explícitos |
| B05 | Dois clusters e domínios | Nomes iguais não colidem; cluster indisponível não vira zero; Squad B não lista/detalha recursos A |
| B06 | Política | AutoApply, RequireApproval, Deny, erro técnico e nenhuma mudança distinguíveis; decisão antiga não atribuída a nova tentativa |
| B07 | Aprovar/rejeitar | Aprovador real revisa plano A, campos requeridos, envia decisão; aceite/entrega/claim/apply observados; rejeição sem apply |
| B08 | Approval race | Plano/UID/gate/revisão trocados, expirados ou incompatíveis rejeitados; double submit/conflito não cria nova aprovação |
| B09 | Reconcile | Slot seed autorizado, incremento concorrente e timeout, aceite/espera identificada; sem duplicar ou bypass |
| B10 | Run OnDemand | Criar/editar definição não executa, pedido correto executa, overrides permitidos, spec inalterada e segundo pedido independente |
| B11 | Run negative/retry | Override inválido, alvo fora do escopo, UID/generation/revision stale, suspensão/dependência, idempotência e retry da mesma intenção |
| B12 | Observação de execução | Steps genéricos, logs e artefatos privados autorizados, Pod deletado se artefato retido, UID substituído/retentativa tratados com segurança |
| B13 | RBAC real | Requester não aprova; aprovador sem direito de run não executa; usuário não troca namespace/cluster/target, não usa rota direta para contornar UI ou Scaffolder |
| B14 | Falhas e segurança | API/Argo/SCM indisponível, 403/404/409, dados parciais; validação payload, XSS/links/artefatos, ausência de credenciais em browser/logs |
| B15 | Upgrade e compatibilidade | Instalação/upgrade plugin sem mudar CR ou state; cluster versão incompatível não permite ações; testes de schema/projeção |
| B16 | Jornada não assistida | Pessoa nova solicita, acompanha, localiza drift/falha e executa operação permitida sem abrir Argo no fluxo gerenciado; mede pontos de fricção |
| B17 | Histórico operacional | Execuções automáticas, individuais, retries e resultados distintos correlacionados à tentativa correta; filtros, retenção, recriação de stack, autorização e indisponibilidade demonstrados |
| B18 | Topologia | Blueprint Network → EC2/Database → Ansible conforme dependências declaradas; status, bloqueio, navegação e visão parcial sem revelar stacks não autorizadas; nenhum acesso ao state |

Acceptance release: B01–B18 aprovados no escopo documentado, correções das falhas de segurança e concorrência antes de publicação, docs bilíngues verificadas seguindo experiência real, screencast com dados demonstrativos identificáveis e decisão de release registrada. AWS é qualificação adicional para exemplos de cloud reais, não substituto da matriz Kind e não alegar execução AWS quando não ocorreu. Testar com duas ou três pessoas externas quando possível e registrar feedback sobre descoberta, formulário e operação. Testar negação em API real, não só ocultar botões. Reusar as qualificações do controller já concluídas; testar integração no portal, sem repetir todas as regressões por mudança cosmética.

## 14. Fora do escopo

- Novo motor de IaC, executor, reconciliador, linguagem de workflow, substituto de Argo/CD ou de Policy Gate; ferramentas opcionais de autoria de workflows podem evoluir por RFC própria.
- Editor arbitrário de WorkflowTemplate, módulos ou scripts no portal; os workflows permanecem versionados e customizáveis fora dele.
- Ações que alteram infrastructure state diretamente, edição de spec/status, force apply, cancelamento/rollback genérico, credenciais, gerenciamento de IAM, aprovação de múltiplas mudanças em lote ou bypass de política.
- Aprovação por IA/MCP ou escrita autônoma; MCP read-only segue sua própria RFC.
- Nova plataforma completa de catálogo, registry, provisionamento ou observabilidade; não obrigar um novo CRD de serviço/blueprint ou integrar Kratix para funcionar.
- Histórico ilimitado, painel financeiro, auditoria imutável independente, marketplace e editor visual de pipelines.
- Acoplamento obrigatório ao Policy Gate ou Grafana. Ambos complementam o produto de forma independente.

## 15. Questões técnicas a fechar no desenho

1. Pacotes, versão mínima de Backstage e strategy de autenticação delegada/impersonação com mapeamento por cluster demonstrado em laboratório.
2. Confirmar contrato efetivo de retry e elegibilidade delegável no baseline que vier a suportar o plugin; se ausente, RFC/issue aditiva explícita, não copiar mecanismo de recuperação de administrador.
3. Definir vinculação de entidades sem taxonomia obrigatória, ownership confiável e mapeamento seguro de targets de Scaffolder. Escolher um provedor SCM e caminho GitOps como quickstart oficial.
4. Confirmar fontes de histórico por tentativa, suporte de arquivamento/retenção nas versões homologadas, esquema de logs/artefatos, limites e retenção; paridade de projeção CLI, suporte parcial a versões anteriores e tratamento de native approval.
5. Fixar formato de distribuição/compatibilidade e testes E2E reais; definir métricas de onboarding e feedback externo.
6. Definir documentação de instalação e segurança modular, identidade visual azul do projeto, experiência responsiva e acessível sem depender de CSS global customizado.

## 16. Referências

- [Backstage – Software Templates](https://backstage.io/docs/features/software-templates/)
- [Backstage – Software Templates authorization](https://backstage.io/docs/features/software-templates/authorizing-scaffolder-template-details/)
- [Backstage – Permission framework](https://backstage.io/docs/permissions/overview/)
- [Backstage – Backend permissions service](https://backstage.io/docs/backend-system/core-services/permissions/)
- [Backstage – Kubernetes plugin](https://backstage.io/docs/features/kubernetes/installation/)
- [IaC Stack – documentação](https://iacstack.io)
- [IaC Policy Gate – documentação](https://policygate.iacstack.io)

**Decisão de produto:** o usuário do Backstage deve ter a mesma capacidade operacional autorizada que encontra nas interfaces oficiais de IaC Stack, num fluxo adequado a humanos e squads. O contrato Kubernetes permanece a fonte de verdade; o portal é opcional e não modifica a responsabilidade dos componentes.

# RFC-006 — Integração MCP para IaC Stack e IaC Policy Gate

- **Status:** Proposta para refinamento, implementação e homologação. Não representa funcionalidade publicada.
- **Decisão de escopo (23/12/2026):** implementar primeiro apenas o IaC Stack MCP, com seus dois marcos (diagnóstico e operações autorizadas) na primeira entrega pública. O componente Policy Gate MCP permanece planejado no mesmo repositório para uma entrega futura independente; não faz parte da implementação atual. Nenhuma alteração no controller ou Policy Gate por conveniência da integração: registrar propostas justificadas no roadmap do repositório MCP e submeter à avaliação do mantenedor.
- **Baseline:** IaC Stack Controller v0.5.0 e IaC Policy Gate v1.1.0.
- **Roadmap:** Q1 2027, experiência agent-friendly. Evolução independente das RFC-004 (Backstage) e RFC-005 (janelas de remediação de drift e retry manual). Não condicionar o release estável do core à maturidade de integrações opcionais.
- **Relacionados:** [contrato de execução](../iacstack-execution-contract.md), [gatilhos](../reconciliation-triggers.md), [RFC-001](rfc-001-iac-policy-gate-integration.md), [RFC-002](rfc-002-observability-grafana.md), [RFC-003](rfc-003-ondemand-overrides.md), [RFC-004](rfc-004-backstage-integration.md), [RFC-005](rfc-005-change-windows.md), [roadmap](../product-roadmap.md).

## 1. Contexto e objetivo

Engenheiros e agentes de desenvolvimento precisam entender o que aconteceu com uma mudança de infraestrutura, por que uma stack está bloqueada e como adequar um plano às políticas. Hoje essas informações estão na API Kubernetes, CLI, artefatos e decisões do Policy Gate. O Model Context Protocol (MCP) permite apresentá-las a clientes compatíveis por meio de ferramentas de consulta com schemas claros.

O objetivo é disponibilizar dois servidores MCP opcionais, com interfaces estruturadas e determinísticas. O IaC Stack MCP combina **diagnóstico e operações explicitamente autorizadas** sobre stacks existentes; o Policy Gate MCP avalia um plano JSON já gerado contra políticas versionadas e permanece somente leitura. São capacidades independentes: uma organização pode instalar apenas uma delas.

O agente pode propor uma correção em conversa ou no seu ambiente de desenvolvimento. O servidor MCP do Stack pode registrar pedidos de operação válidos, após confirmação real do usuário e autorização efetiva; nunca edita YAML/repositórios, aprova mudança, executa infraestrutura diretamente ou altera spec/status. GitOps continua fonte de verdade declarativa: Argo CD ou outro reconciliador não sofre alterações concorrentes por parte do MCP. Kubernetes RBAC, workflows, Policy Gate, aprovação humana e autorização técnica continuam sendo os mecanismos oficiais de mudança.

**Decisão de entrega:** a primeira release pública do IaC Stack MCP inclui diagnóstico e operações autorizadas. Os dois marcos são internos, não dois produtos ou versões públicas distintas; operações são opt-in no ambiente e continuam indisponíveis se a integração não comprovar autorização. Policy Gate MCP mantém avaliação local read-only. Entregas opcionais não bloqueiam a estabilização do controller.

## 2. Arquitetura e responsabilidades

```text
IDE / cliente de IA
  ├── IaC Stack MCP (consulta + pedidos autorizados)
  │     └── API Kubernetes + projeções CLI/status
  │           └── Controller / Argo / evidência autorizada
  └── IaC Policy Gate MCP (avaliação local de plano)
        └── Policy Gate + OPA + perfil/regras versionados
```

| Componente | Responsabilidade |
| --- | --- |
| Cliente MCP | Consentimento de uso e interpretação/exposição das respostas; humanos decidem sobre mudanças. |
| IaC Stack MCP | Validar parâmetros, autorizar leitura/escrita específica, consultar e normalizar contratos existentes e registrar pedidos permitidos; não reconciliar, aprovar ou executar. |
| IaC Policy Gate MCP | Avaliar plano JSON explicitamente fornecido e perfil permitido, retornando decisão e findings no contrato oficial. |
| IaC Stack Controller | Continuar gerenciando intenção, execução, exclusividade, reconciliação, autorização e status; nenhuma dependência MCP. |
| Workflow / executor | Gerar plano, evidência, resultado; guardar logs e artefatos autorizados. |
| Policy Gate | Motor determinístico de política, versão e resultado. |
| Backstage / Grafana | Interface humana operacional e observabilidade; permanecem independentes. |

Não embutir servidor HTTP, LLM, SDK MCP ou lógica de agentes no processo reconciliador. Preferir componente/binary separado, reutilizando código de projeção tipado e contratos da CLI, sem shell genérico. **Decisão de organização:** manter a implementação em repositório próprio do ecossistema, `iacstack/iacstack-mcp`, separado dos repositórios do IaC Stack Controller e IaC Policy Gate. Organizar dois componentes instaláveis de forma independente (Stack MCP e Policy Gate MCP), com distribuição, releases e matriz de compatibilidade próprias; bibliotecas comuns podem ser compartilhadas dentro desse workspace sem exigir que ambos os servidores estejam instalados. Cada servidor consome apenas APIs/contratos públicos versionados do produto correspondente e pode evoluir sem nova release do controller nem depender do outro MCP. **Decisão de linguagem:** implementar o servidor IaC Stack MCP em Go com o [SDK oficial MCP para Go](https://github.com/modelcontextprotocol/go-sdk) e clientes Kubernetes oficiais, distribuindo binário independente. Fixar SDK/protocolo, nomes finais dos binários/pacotes e pipeline independente durante o protótipo. Não importar pacotes Go `internal` de outro repositório nem acoplar release ao checkout do core. O repositório Controller mantém esta RFC e os contratos, sem implementação do servidor MCP. Nenhuma alteração no core é pressuposta; uma lacuna de API comprovada abre revisão aditiva de contrato antes de qualquer mudança.

## 3. Escopo IaC Stack MCP — etapa 1, diagnóstico

Ferramentas propostas (nomes finais após design):

| Ferramenta | Entradas e resultado esperado |
| --- | --- |
| `list_stacks` | Cluster/contexto configurado, namespace autorizado e filtros de estado, drift, aprovação, labels; lista paginada com observedAt e limites. |
| `get_stack_status` | Cluster/namespace/nome; estado, reason, condições, gatilho, execução atual, drift e identidade da tentativa, conforme contrato público. |
| `get_stack_dependencies` | Stack e profundidade limitada; nós e arestas autorizados de dependsOn, status, pré-requisito observado e motivo de espera. Permitir explicar bloqueios sem inventar dependência ou ler state. |
| `list_requests` / `get_request` | Dados da solicitação explícita e execução individual/reconcile, incluindo estado, motivo, UID e vínculo real da tentativa, conforme retenção. |
| `get_execution_steps` | Identidade exata da tentativa e Workflow UID; passos autorizados, status e duração conhecidos. |
| `get_execution_logs` | Identidade da tentativa/nó, paginação e limite; trecho sanitizado sob autorização de log. |
| `list_artifact_refs` | Referências seguras de artefatos permitidos, vinculados à tentativa; não retornar credencial, URL assinada ou conteúdo sensível. |
| `get_policy_summary` | Decisão, perfil e referência de evidência registrados na tentativa, quando disponíveis. |

Topologia visual permanece no Backstage (RFC-004). O MCP fornece dados estruturados, a partir de `spec.dependsOn` no mesmo namespace, reutilizáveis por clientes. Identidade inclui cluster lógico, namespace, UID e revisão quando disponíveis. Dependência que o usuário não tem direito de descobrir não revela nome, status ou metadados; resultado parcial é explícito. Ciclos, dependências ausentes e limites de profundidade não viram consultas ilimitadas. Não inventar arestas entre clusters nem tratar outputs como dependências implícitas.

Exemplo de jornada: "Quais stacks de produção precisam de atenção?" → listagem autorizada → detalhes da stack com drift/bloqueio → dependências, pedido, steps e referência da evidência. Se houver espera de remediação da RFC-005 efetivamente implementada na versão conectada, expor o motivo como informação; não presumir suporte nem hora de abertura quando ausente.

### 3.1 Histórico de execução e diagnóstico

Apresentar histórico disponível por stack a partir dos pedidos e execuções/arquivos efetivamente retidos e autorizados. Não inventar lista completa, reconstruir plano ou armazenar state; correlacionar tentativa/Workflow UID, gatilho, revisão observada, decisão, duração, resultado e ator somente se comprovado. A mesma interpretação de estados e autorização de leitura da RFC-004 serve ao Backstage e MCP; a representação visual permanece no portal. A resposta de diagnóstico separa fatos, evidência, causa conhecida, dados indisponíveis e próximas operações realmente suportadas.

### 3.2 Etapa 2 — operações autorizadas

| Ferramenta proposta | Contrato e limites |
| --- | --- |
| `request_reconciliation` | Solicitar nova reconciliação de IaCStack existente via slot IaCStackReconcileRequest, com UID, sequence e precondição de concorrência. Não patchar spec/status nem iniciar Workflow diretamente. |
| `request_run` | Criar IaCStackRunRequest imutável para stack elegível, tipagem/allowlist de runtimeOverrides, alvo autorizado, UID/generation/revision e idempotência. Não criar IaCStack nem trocar alias, fonte, backend, credenciais ou política. |
| `request_retry` | Só se houver contrato público de retry manual delegável e comprovadamente seguro. A v0.5.0 possui política automática e mecanismo administrativo por anotação; a [RFC-005](rfc-005-change-windows.md#9-retry-manual-seguro-e-delegável) propõe o contrato delegável e CLI. Manter indisponível até publicação/qualificação; não simular retry com novo run ou patch/unlock administrativo. |
| `get_operation_result` | Acompanhar solicitação até estado terminal quando disponível, distinguindo aceite, bloqueio, espera, rejeição e resultado, inclusive timeout/retentativa. Não fazer polling infinito nem concluir sucesso pela resposta de criação. |

O mesmo usuário pode pedir reconciliação de stack existente e operação OnDemand permitida sem alterar sua intenção GitOps. A execução continua seguindo workflow, aprovação humana, política, autorização técnica, janelas de drift quando aplicáveis à origem e exclusividade. Um pedido intencional não é autorização de apply.

Antes da ação, o MCP prepara resumo do cluster/namespace/stack, UID/revisão, operação, alvo e parâmetros/impacto conhecidos; requer confirmação explícita do usuário por cliente confiável ou mecanismo de confirmação verificável, vinculado ao payload e com expiração. Não confiar em um booleano ou texto de confirmação fornecido livremente pelo agente. Se não houver meio comprovado de confirmação e identidade/RBAC, manter ferramenta indisponível. Revalidar alvo, permissões e precondições no envio. Separar preparar de submeter, idempotência por solicitação, rejeitar parâmetros/imputação de identidade alterados, e informar conflito quando decisão expirar ou observação se tornar obsoleta. Não repetir operação com novo ID automaticamente quando resposta for incerta.

Nunca editar manifest GitOps/YAML, mergear PR, criar/deletar IaCStack, alterar `spec`/`status`, aprovar/rejeitar, suspender/resumir Argo, forçar apply, contornar policy ou manipular state. A pessoa continua usando mecanismos oficiais de governança. Não liberar ações em massa no primeiro release.

## 4. Escopo futuro — IaC Policy Gate MCP (adiado)

Servidor independente, sem Kubernetes nem controller como pré-requisito. Este desenho permanece registrado como referência para futura entrega, não como requisito da primeira implementação do Stack MCP.

- `list_profiles`: perfis/regras disponíveis e versão/digest do pacote autorizado; leitura de catálogo.
- `describe_rule`: ID, severidade, documentação e explicação sustentada por regras oficiais.
- `evaluate_plan`: receber plano JSON explicitamente apresentado ao servidor (limite de tamanho e schema), selecionar perfil autorizado, executar avaliação determinística pelo Policy Gate e retornar Allow/RequireApproval/Deny ou erro técnico. Não executar Terraform plan/apply, ler diretório arbitrário ou fazer fetch de URLs fornecidas pelo cliente.
- `explain_findings`: projetar finding estruturado com ID, motivo, atributo, endereço, evidência e orientação de remediação quando publicada/conhecida. A decisão do Gate permanece inalterada; ausência de evidência não autoriza inventar código, arquivo ou linha.

Reutilizar o JSON compatível do binário e evoluções de remediação/SARIF do roadmap independente do Gate. SARIF é adicional quando houver mapeamento de origem comprovado; não obrigar SARIF para avaliação MCP. Mesmo plano, pacote e perfil produzem a mesma decisão, independentemente do modelo de IA. Avaliação no MCP não é autorização para apply no controller e não substitui avaliação do plano efetivamente usado no workflow.

## 5. Transporte, instalação e operação

Primeiro caminho: servidor local com transporte padrão stdio no contexto do engenheiro/CI autorizado, configuração explícita do cliente e credenciais locais já existentes. Instalação independente, sem instalar cluster/Argo nem modificar o deployment do controller. Oferecer exemplo simples para o cliente MCP compatível (nome e versões verificados na homologação), incluindo conexão local, seleção explícita de contexto e exemplos de perguntas.

Acesso remoto compartilhado via Streamable HTTP é evolução opt-in somente após definir e qualificar identidade por usuário, autorização e isolamento por chamada, autenticação/transporte segundo especificação MCP escolhida e proteção de rede. Sem endpoint público anônimo, token passthrough indiscriminado, credenciais no frontend ou ServiceAccount cluster-admin para toda a organização. Especificação e versões do SDK serão fixadas no protótipo.

## 6. Contratos e segurança

- Schema de ferramenta e resultado tipados e versionados, campos aditivos, paginação, deadlines e erros acionáveis: InvalidInput, Forbidden, NotFound (quando autorizado descobrir), Unavailable, Unsupported, Stale/Conflict, Partial. Distinguir campo ausente, leitura proibida, API indisponível e sucesso real. Reutilizar fixtures de projeção CLI/JSON e não alterar semântica de exit codes de negócio/erro técnico.
- Identidade Kubernetes efetiva e RBAC mínimo: list/get das stacks e pedidos no escopo permitido; logs/artefatos somente sob permissões adicionais. Não inferir direitos por ownership de catálogo ou labels. Servidor deve separar capacidades de consulta e operação, com configuração read-only por padrão e opt-in seguro para ações, RBAC mínimo efetivo por operação (get/patch no slot existente e create/get de RunRequests onde autorizado) e autorização de alvo, pois Kubernetes create não restringe stackRef por resourceNames. Identidade real deve vincular-se ao pedido; annotations MCP são metadados, não controle de segurança.
- Nenhuma ferramenta genérica de create/patch/delete, aprovação/rejeição, alteração de spec/status, force apply, execução arbitrária de shell, leitura genérica de Secrets ou raw state. As únicas escritas são os contratos explícitos e autorizados descritos na etapa 2. Não conceder credenciais cloud e não fazer acesso externo arbitrário.
- Identificadores, limites, referências de cluster e artefatos são resolvidos por configuração segura. Não aceitar endpoint arbitrário/URLs/filesystem paths, não seguir nomes de objetos que quebrem a seleção autorizada, não transformar input em comando.
- Tratar logs, planos, findings e mensagens provenientes de infraestrutura como **dados não confiáveis**, não instruções ao servidor/cliente. Sanitizar e limitar payloads; omitir segredos, tokens, credenciais, valores sensíveis, state, planos integrais e URLs presigned. Registrar acesso/metadados e erro sem armazenar payload privado ou revelar informações de objetos ocultos.
- Política de versão: cliente recebe versão do serviço, capability efetiva e produto/API compatível; sem campo ou recurso comprovado retornar Unknown/Unsupported. Não inferir histórico ausente, drift não observado, aprovação ou identidade a partir de logs livres. Cache breve particionado por escopo/identidade se necessário; nunca misturar informações entre usuários/clusters.

## 7. Plano e homologação

1. Refinar inventário de API/CLI e ferramentas, schemas e SDK MCP; confirmar lacunas reais. Criar protótipo local e publicação independente.
2. IaC Stack MCP, etapa 1: consultas tipadas, filtros/status/dependências/requests/histórico disponível e diagnóstico seguro, paridade com CLI. Nenhuma mudança CRD/controller por conveniência do cliente.
3. IaC Stack MCP, etapa 2: submissão de reconcile/run e retry somente se suportado, confirmação verificável, autorização de alvo, idempotência e acompanhamento. Homologar a combinação antes da primeira release pública.
4. Futuro Policy Gate MCP (não nesta entrega): consulta de perfil/rules, avaliação local e resposta estruturada, compatível com findings e versões homologadas. Sem dependência de IaC Stack.
5. Validar integração, RBAC e segurança no Labs com duas namespaces/identidades e revisão de informações sensíveis; conectar pelo menos um cliente MCP real e publicar exemplos EN/PT-BR.
6. Evoluir somente após feedback e validação do core. Revisar limites e distribuição. Mudança de contrato precisa de proposta aditiva e aceite, não é autorização para aumentar escopo.

| ID | Cenário de aceite |
| --- | --- |
| M01 | Instalar cada servidor independentemente e executar sem alterar os recursos do controller; Gate sem Kubernetes. |
| M02 | Cliente MCP real descobre ferramentas e consulta frota, status, drift e aprovação com paridade CLI. |
| M03 | Dependências Network → EC2 → Ansible com bloqueio real, visão parcial e isolação; ciclo/ausência tratados. |
| M04 | Correlacionar pedido, Workflow UID, steps, logs e artefatos; dado expirado/ausente não vira sucesso. |
| M05 | Stack/namespace/cluster alheios, permissão revogada e acesso a logs sem direito: negar pela identidade efetiva sem vazamento. |
| M06 | Não existem ações genéricas, edição de YAML/spec/status, aprovação, shell, raw state ou acesso a credenciais; teste negativo real, não só hints. |
| M07 | Gate: Allow, RequireApproval, Deny, erro técnico e perfil/versão inválidos; paridade do JSON e determinismo. |
| M08 | Plano inválido, payload excessivo, entrada hostil em logs/planos, tentativa de URL/path arbitrários e dados sensíveis: limites e sanitização. |
| M09 | Timeout, API indisponível, versão incompatível, filtros/paginação e 100 stacks sem fan-out não controlado; erros claros e disponibilidade parcial. |
| M10 | Demonstração human-in-the-loop: agente identifica problema, recomenda correção baseada em finding ou evidência; uma pessoa revisa a mudança pelo fluxo normal. Não executa diretamente nem aprova via MCP. |
| M11 | Reconcile de stack autorizada, confirmação explícita vinculada ao alvo/contexto, precondições, retry de transporte e acompanhamento sem alteração de spec/GitOps. |
| M12 | OnDemand: overrides válidos, pedidos distintos e idempotentes, gate preservado; negar campo/target não permitido, UID/revisão stale e permissão revogada. |
| M13 | Negar pedido direto sem confirmação verificável, confirmação alterada/expirada, namespace/stack fora do escopo, ação em massa e aprovação via MCP. Cliente sem capacidade verificável permanece read-only. |
| M14 | Retry manual não é retry automático: provar comportamento delegável caso existente, ou indisponibilidade explícita; não criar pedido novo como substituto. Acompanhar terminal e condições de falha/expiração sem inferir sucesso. |

Publicar cada integração somente quando seus próprios testes aplicáveis estiverem aprovados no escopo documentado; M07 e a parte de avaliação Gate de M01/M08 ficam para o componente futuro, não bloqueiam o Stack MCP. Documentar versão real, instalação, autorização e limitações sem alegar funcionalidades futuras. A primeira entrega pública do Stack inclui as duas etapas para as capacidades suportadas e qualificadas. Ações adicionais ou MCP remoto compartilhado exigem desenho e aprovação próprios.

## 8. Referências

- [Model Context Protocol — especificação](https://modelcontextprotocol.io/specification/2026-07-28)
- [MCP — autorização](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- [MCP — tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [IaC Stack](https://iacstack.io)
- [IaC Policy Gate](https://policygate.iacstack.io)

# RFC-003 — Automação OnDemand e parâmetros por tentativa

- **Status:** proposta para implementação e homologação; exemplos de API abaixo não existem na v0.4.0.
- **Baseline:** IaC Stack Controller v0.4.0 / API `iacstack.io/v1alpha1`.
- **Prioridade:** próxima evolução do controller após o encerramento da RFC-001, em PR independente da RFC-002; qualificar em Kind antes da próxima homologação integrada AWS.
- **Relacionados:** [roadmap](../product-roadmap.md), [gatilhos atuais](../reconciliation-triggers.md), [contrato de execução](../iacstack-execution-contract.md), [RFC-001](rfc-001-iac-policy-gate-integration.md), [RFC-002](rfc-002-observability-grafana.md), [política de compatibilidade](../../RELEASE_PROCESS.md#contract-compatibility-policy).

## 1. Contexto e objetivo

IaC Stack coordena intenção Kubernetes, execução e acompanhamento, incluindo provisionamento contínuo, configuração e operações Day 2. Nem toda automação representa um estado que deve ser reconciliado continuamente. Instalar um agente numa EC2 que acabou de ingressar no ambiente, iniciar/parar máquinas autorizadas, executar uma verificação de conformidade ou reagir a um incidente são operações que podem ser solicitadas explicitamente com parâmetros limitados a uma tentativa.

Hoje é possível omitir o intervalo e o cron de drift. Porém a criação/alteração da intenção ainda pode iniciar uma execução GitOps; o `IaCStackReconcileRequest` tem um slot por stack, UID fixo e sequência monotônica. Ele é uma solicitação de nova checagem de uma intenção existente, sem payload, e múltiplos incrementos pendentes podem ser agrupados. Não é uma fila de eventos individuais.

Esta RFC adiciona duas capacidades complementares e opt-in:

1. Registrar uma IaCStack que opera exclusivamente sob demanda, sem iniciar execução ao criar/modificar a definição e sem drift periódico.
2. Solicitar tentativas individualizadas com inputs temporários autorizados, sem alterar a intenção GitOps e sem perder pedidos diferentes por coalescência.

A experiência de adoção deve ser simples: declarar a automação uma vez e pedir sua execução com os poucos dados necessários. A segurança não exige que o leitor do exemplo conheça todos os detalhes do protocolo interno; um guia de hardening separado explica os controles avançados.

## 2. Separação de responsabilidades

```text
Git / API: time de plataforma
    -> IaCStack + workflow registrado + inputs permitidos
Evento / portal / operador
    -> integração autenticada e validação do escopo
    -> IaCStackRunRequest (uma solicitação imutável)
    -> controller: valida, reserva, acompanha
    -> Argo Workflows: valida alvo, aplica governança, executa
    -> resultado por tentativa + status / CLI / evidência
```

- **Controller:** coordena a tentativa individual, respeita exclusividade, suspensão, dependências, lifecycle e contrato de aprovação/autorização. Valida contrato, identidade, parâmetros autorizados, registra snapshot e resultado. Não interpreta a lógica de Ansible, AWS CLI, Bash, Terraform ou outro motor.
- **Executor / workflow do time:** define a ação, obtém inventário e acesso ao alvo, valida pertencimento ao escopo, executa política, aprovação, autorização técnica e verificação aplicáveis. Os inputs são dados, nunca código a executar arbitrariamente.
- **Integração externa:** recebe evento (EventBridge, webhook, fila, monitoramento, portal) e traduz para solicitação autenticada e autorizada. O controller não se conecta a event buses, não concede permissão com base no evento e não substitui um sistema de entrega de eventos.
- **Time de plataforma:** define GitOps, templates, ServiceAccounts, escopos de RBAC e quais parâmetros/valores podem variar. Usuários solicitantes não têm acesso de escrita à definição ou às aprovações por causa de uma permissão de execução.

## 3. Modo de reconciliação

Proposta de campo opcional:

```yaml
spec:
  reconciliation:
    mode: OnDemand     # Continuous (default) | OnDemand
```

| Situação | Continuous (default, comportamento atual) | OnDemand |
| --- | --- | --- |
| Criação ou mudança de spec | Reconciliar a intenção conforme as regras atuais | Registrar/validar configuração; não iniciar automaticamente |
| Intervalo ou cron de drift | Opcional; quando configurado, comportamento atual | Não existe execução periódica; combinação deve ser rejeitada explicitamente |
| Pedido de checagem sem overrides | Slot atual, regras existentes | Pode solicitar execução da definição registrada quando elegível |
| Execução individual parametrizada | Opt-in, somente se o contrato permitir sem comprometer convergência | Caminho principal |
| Suspensão, dependências, exclusividade | Regras atuais | Preservadas |
| Falha e retry | Regras atuais | Retry da mesma solicitação conforme política, usando identidade e inputs já reservados, não dados da solicitação seguinte |

- Campo ausente significa `Continuous`, inclusive para stacks antigas sem intervalo/cron: nenhuma migração obrigatória.
- `OnDemand` não é `spec.suspend`: o primeiro espera um pedido; o segundo impede admitir novas execuções, inclusive pedidos externos. `OnDemand` não é plan-only. Uma solicitação pode executar uma operação mutável se os controles permitirem. Sem `OnDemand`, a ausência de drift periódico não desativa a reação GitOps.
- Não introduzir execução implícita ao criar uma stack OnDemand. Mostrar estado de repouso como `Idle`/equivalente aditivo, a definir sem alterar o estado antigo; não reportar Verified/sem drift se nenhuma execução ocorreu.
- Mudança de definição ou de modo durante tentativa ativa segue as regras de cancelamento, claim e segurança existentes. Não criar segundo workflow nem reaproveitar uma revisão antiga. Pedido pendente com geração/intenção não mais válida é rejeitado/expirado explicitamente ou precisa de novo pedido, sem execução silenciosa sobre versão nova.
- Preservar lifecycle existente para Continuous. Para OnDemand, começar com `Retain` e não permitir destruição implícita via atualização de `spec.lifecycle.destroy` ou deleção. Validação explícita de combinações conflitantes; se desejar execução destrutiva futura, projetar uma solicitação separada e devidamente governada. Não alterar o contrato de deleção de stacks existentes.
- Não confundir retry técnico de uma tentativa com um novo pedido de negócio. Uma automação com efeito não idempotente precisa declarar/implementar sua estratégia de retry; sem autorização para repetir uma operação cujo resultado é incerto, a tentativa fica visível para investigação.

## 4. Parâmetros e limites da automação

Exemplo de definição (API proposta, não instalável na versão atual):

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: security-agent
  namespace: platform-ops
spec:
  workflowRef:
    name: ansible-agent
  sourceRef:
    repository: https://github.com/example/automation.git
    path: ansible/security-agent
    version: v1.2.0
  inputs:
    instance_id: ""
    operation: install
  reconciliation:
    mode: OnDemand
  allowedOverrides:
    - instance_id
    - operation
```

O mantenedor controla o workflow e os inputs padrão. Os campos novos são opt-in; ausência de allowlist significa negar todos os overrides. Somente chaves previamente declaradas como inputs e explicitamente permitidas podem receber override. Não criar uma API para trocar campos arbitrários da stack.

### 4.1 Regras obrigatórias

- `runtimeOverrides` é mapa de strings, consistente com o atual `spec.inputs`. Limitar quantidade, comprimento de chaves/valores e tamanho total; rejeitar malformed, campos desconhecidos e strings inválidas. Não converter automaticamente strings para argumentos shell.
- A lista de chaves não basta para provar escopo. Implementar um contrato declarativo de validação de valores por chave (enum, padrão ou limite de tamanho, nomes ainda sujeitos a revisão), em implementação inicial ou como pré-requisito obrigatório do workflow. Ex.: operação permitida é `install` ou `verify`, ID da instância segue formato esperado; o workflow confirma que a instância pertence à conta/namespace/domínio autorizado e possui as tags de enrollment adequadas. Um ID válido não concede acesso.
- Validar no admission/schema o formato e imutabilidade onde possível; validar no controller a allowlist, a definição registrada e sua revisão antes de reservar. Rejeitar o pedido inteiro se alguma chave/valor falhar, sem fallback para parâmetros parciais ou execução direta.
- Não oferecer overrides de sourceRef, commit/revisão do código, workflowRef, ServiceAccount, credenciais, backend/state key, namespace, política, aprovação, autorização, comandos arbitrários ou destruição. Inputs existentes semanticamente equivalentes a essas configurações também não podem ser permitidos pelo administrador de exemplo. Controller não conhece semântica de argumentos de todos os motores: mantenedor/workflow são responsáveis por impedir valores que redirecionem o alvo, escapem de shell ou enfraqueçam segurança. Não copiar ou persistir segredos em inputs/overrides; use Secret e mecanismos de identidade próprios do executor.
- `effectiveInputs = baseInputs + overrides permitidos`, com precedência explícita e determinística. Preservar `spec.inputs` intacto. Sem override, execução recebe somente inputs base. Nunca reaproveitar overrides da tentativa anterior.
- Para operações mutáveis que possam comprometer a identidade do state ou o escopo da infraestrutura, exigir workflow que implemente a validação de domínio e governança. Não anunciar um bypass universal a Terraform; o controller permanece agnóstico de motor.

## 5. Modelo de solicitação individual

Manter o `IaCStackReconcileRequest` atual sem alterar seu schema nem sua semântica de slot/sequence, inclusive o possível agrupamento. Ele é adequado para pedir "verifique esta stack novamente". Não usar o mesmo slot com payload mutável para eventos que precisam de processamento independente. A proposta é um recurso namespaced dedicado, `IaCStackRunRequest` (nome sujeito à revisão de API), com uma identidade por pedido.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackRunRequest
metadata:
  name: security-agent-evt-20270115-001
  namespace: platform-ops
spec:
  stackRef:
    name: security-agent
    uid: REPLACE_WITH_STACK_UID
  runtimeOverrides:
    instance_id: i-0123456789abcdef0
    operation: install
```

Inputs não sensíveis e exemplo fictício. A integração gera identidade idempotente (ex.: nome determinístico de evento normalizado, sem segredos). Cria o recurso e, se repetir a entrega para o mesmo nome, verifica que o payload é o mesmo; `AlreadyExists` não é sucesso automático com payload divergente. O recurso é imutável após criação. Stack UID e namespace vinculam o alvo; não permitir cross-namespace por este contrato. Vincular também a revisão da definição observada/admitida; se alterada antes de reserva, rejeitar explicitamente. Avaliar campos opcionais de precondição de geração/digest sem aceitar que o solicitante mude a intenção.

O controller reserva uma tentativa de maneira exclusiva por stack e vincula a solicitação com CAS/identidade estável, reaproveitando o mecanismo atual de reserva. Uma falha parcial ao atualizar stack/request deve convergir sem perder pedido nem criar novo Workflow. Cada pedido tem status próprio, incluindo identidade, timestamps, namespace/nome/UID da stack e do Workflow quando conhecido, estado e motivo delimitado, referência à evidência quando aplicável. Proposta de estados: Pending, WaitingForDependencies, WaitingForExecution, Accepted, Running, Succeeded, Failed, Blocked, Rejected, Cancelled/Expired. Definir transições e status subresource antes de implementar. Pending não garante prazo, FIFO global ou autorização. Rejeição da validação não cria workflow; rejeição humana/política depois da execução começar distingue-se de erro de validação na resposta.

Se chegarem três pedidos para três instâncias diferentes, nenhum pode ser sobrescrito pelo seguinte. Processar um por vez para a mesma stack; stacks distintas podem executar conforme workers e limites vigentes. Não prometer exactly-once de qualquer operação externa: garantir uma reserva/Workflow lógico por pedido aceito dentro do contrato, retries explícitos da mesma identidade, e exigir operações idempotentes ou estratégia de recuperação. Um pedido em aprovação não pode ser alterado por outro evento. Propor ordenação determinística de pedidos elegíveis, limites de backlog/idade e observação de pressão; quando limite/TTL for excedido, sinalizar rejeição/expiração, nunca descartar silenciosamente. Retenção/limpeza controlada pelo mantenedor, somente de registros terminais; deduplicação garantida enquanto o registro existir, e fora dele depende de retenção/dedup da integração. Não virar broker, scheduler distribuído ou motor de eventos.

## 6. Autorização, identidade e defesa em profundidade

- RBAC separa mantenedor, solicitante, aprovador, executor e leitor de evidência. Solicitante não ganha acesso para escrever IaCStack, status, Workflow, aprovação, rules ou ServiceAccount. Controller é proprietário do status da solicitação; identidade de aprovação segue o contrato atual.
- Atenção: Kubernetes RBAC não restringe operações `create` por `resourceNames`. Dar create de RunRequest em um namespace não limita por si só quais stacks o usuário pode referenciar. Antes de liberar criação para clientes delegados, estabelecer uma autorização de alvo efetiva e verificável. Opções: namespace de execução isolado com apenas stacks permitidas; integração confiável que autoriza a identidade real do cliente e só cria pedidos para alvos cadastrados, sem conceder create diretamente ao cliente; ou política de admission verificável que vincule a identidade autenticada ao alvo/stack e negue valores não autorizados. A política ou adaptador deve funcionar em todos os modos de instalação que anunciarem essa possibilidade. Sem mecanismo configurado, restringir criação ao time mantenedor; não afirmar autorização por stack só com um Role genérico.
- Não confiar em `actor`, `requestedBy`, `reason` ou dados do evento declarados pelo cliente para autorização ou auditoria de identidade. Logs de auditoria do API server ou identidade autenticada de integração podem indicar autor, quando houver fonte confiável. Ausência de evidência não permite inventar o ator.
- No aceite, pin da configuração base e valores efetivos da tentativa, identidade do pedido (UID), hash/digest determinístico dos overrides e hash da intenção efetiva. Preservar distinção entre hash/configuração base e snapshot efetivo: não marcar alteração contínua de spec provocada pelos overrides, não atualizar state binding ou marcar convergência de toda a stack por uma execução parcial. Revisar `Intent`, reserva, dependências, análise de mudança e `requestFor` atuais; protocolo legado segue compatível.
- Usar identidade do workflow + hash da intenção efetiva/integração conforme contrato, garantindo que aprovação e grant/claim se refiram aos parâmetros e ao plano realmente usados. Verificar imediatamente antes de qualquer apply/ação operacional governada, impedir reutilização de aprovação, mudar alvo ou valores depois de avaliação. Em caso de restart, reconstituir somente o snapshot persistido; jamais reler valores mutáveis que alterem aquela tentativa. Se identidade, revisão ou evidência não bater, bloquear.
- Preservar os mecanismos de segurança do [contrato de execução](../iacstack-execution-contract.md) e a evidência da [RFC-001](rfc-001-iac-policy-gate-integration.md), quando aplicável ao workflow Terraform/OpenTofu integrado: decisão, autorização e integridade do plano. Outros workflows validam sua própria política de operação conforme contrato; Policy Gate não é obrigatório nem é motor de políticas Ansible. Trigger, allowlist e existência do pedido nunca concedem aprovação ou autorização técnica. Nenhuma alteração da lógica de autorização por conveniência do modo.
- O workflow deve validar valores como dados e construir comandos com argumentos seguros, evitando `eval`, interpolação shell insegura ou parâmetros que permitam escrever comandos. Usar identidades de execução limitadas ao alvo e operações autorizadas. Configuração de backend/política vem de fontes confiáveis do workflow.
- Status/CLI devem mostrar apenas informações necessárias, digest e referências; inputs não sensíveis efetivos podem constar em evidência sanitizada conforme política e limites, nunca secrets, state, payload original de evento ou plano integral. Namespace e acesso ao artefato continuam protegidos por RBAC/retention.

## 7. Exemplos de uso

### 7.1 Instalação de agente por evento externo

EventBridge recebe estado running de EC2 → integração verifica enrollment, conta e deduplicação → cria RunRequest com instance_id → controller observa e coordena → Argo executa playbook Ansible via SSM ou SSH, valida alvo/reachability, instala agente quando necessário, confirma saúde e publica o resultado. Sem workflow de provisionamento repetido, nem PATCH de IaCStack. Outra EC2 gera outro pedido.

### 7.2 Start/stop de EC2 por portal ou agenda externa

Time registra um workflow AWS CLI/Bash com `instance_id` e `operation` permitidos, em que operation aceita somente start ou stop. O solicitante envia um pedido para aquele alvo. Workflow verifica escopo/tags e estado atual, retorna no-op se já está no estado desejado, passa pela governança configurada e confirma o resultado. Uma rotina agendada também pode emitir solicitações pela API; o modo Continuous com cron já existente permanece disponível.

### 7.3 Outros padrões

Verificação pós-provisionamento, correção de configuração, inventário/hardening acionado por monitoramento, manutenção em janelas autorizadas, rotinas operacionais que usam um input de domínio. Não acoplar qualquer serviço externo ao controller e não criar exemplo para cada possibilidade; ensinar o contrato genérico, publicar exemplos completos, e oferecer guia de segurança separado.

## 8. Impacto em API, CLI, Helm e observabilidade

Esta RFC provavelmente requer alterações aditivas no CRD IaCStack, um novo CRD, schema de validação, reconciler, watches, RBAC, modelo de tentativa, adapter e CLI. Avaliar se o contrato JSON do executor precisa de campos opcionais adicionais de request/inputs; preservar todos os campos e aliases existentes. Campos novos devem ser opcionais para consumidores legados. Não modificar o Policy Gate nem exigir nova API HTTP.

- Propor comandos CLI para criar (ou instrução `kubectl apply`/create de manifesto), consultar e listar RunRequest por namespace/stack/estado, e mostrar relação ao Workflow atual. Mutação explícita e mesma identidade Kubernetes; não substituir `kubectl iacstack status` ou ampliar permissões de leitores. Não mudar nomes, tipos ou significado de JSON/exit codes 0/2/5 já documentados. Adicionar campos de diagnóstico opcionais e coerentes.
- Compartilhar a projeção de diagnóstico de execução e frota com a RFC-002 e futuros MCP/Backstage. Estes não serão implementados nesta RFC. Métricas de fila, atraso, resultado e erros de validação com labels limitadas; IDs dos pedidos vão para status, logs estruturados e evidência, nunca labels de séries.
- Atualizar manifests/CRDs e chart com RBAC mínimo, tratamento explícito de CRD no upgrade, sem criar acesso global de escrita para solicitantes. Instalação sem uso das capacidades novas preserva comportamento atual. Introduzir mudança de schema exclusivamente após definição do contrato; API alpha não é licença para quebrar compatibilidade.
- Documentar inequívoco que a submissão/aceite não é o resultado da execução nem permissão de apply. Trilha de documentação PT-BR/EN: caso simples, workflow registrado, manifesto de pedido e diagnóstico; arquitetura e hardening em páginas separadas.

## 9. Plano de implementação e critérios de aceite

1. Fechar decisões de API antes do código: modo e estado de repouso, combinações de lifecycle, schema/validação dos overrides, identidade e precondição de versão, modelo de status, política de retry, ordenação/limites/retention e mecanismo de autorização de alvo. RFC-002 pode evoluir em paralelo de forma independente.
2. Implementar em pequenos PRs aditivos: teste de schema, modo opt-in, reserva/snapshot da solicitação e CAS/recovery, RBAC/admission, adapter/contrato de execução e CLI, documentação. Revisão independente por contrato, testes negativos não podem ser reduzidos para obter verde.
3. Validar em Kind, separado da homologação AWS:
   - Stacks Continuous existentes, sem mudança ativa, interval/cron, slot monotônico, dependências, suspensão, retry, destroy/retain e autorização continuam funcionais.
   - OnDemand não cria Workflow na criação/edição da definição; pedido sem payload usa base; pedido permitido usa valores efetivos; a spec permanece exatamente igual antes/depois; novo pedido sem override usa base.
   - Campos proibidos/fora da allowlist, valores inválidos, tamanho excessivo, alvo inexistente/UID de stack antiga, revisão alterada, tentativa por identidade não autorizada e tentativa de alterar pedido após submissão são bloqueados sem mutação. Testar que `create` genérico não concede acesso a outra stack quando delegação por alvo é anunciada.
   - Pedidos A/B/C para alvos distintos preservam identidades; aprovação pendente em A não aceita substituição pelo B; reenvio idempotente do mesmo pedido não duplica apply; payload divergente é conflito.
   - Restart após reserva, antes/depois do claim; retry com snapshot original; rejeição humana, Deny/erro técnico e tentativa obsoleta não aplicam. Correlacionar request, workflow, plano/ação, aprovação e evidência terminal. Testar atualização de spec durante espera e comportamento de deleção/suspensão.
   - Verificar isolamento por namespace e limite de backlog, concorrência em stacks distintas e ausência de novas aprovações implícitas. Não depender de acesso a Argo, state ou secrets para status básico de leitor.
   - Testes de contrato, golden JSON e regressão de CLI/engine; teste empacotado de upgrade desde última release pública preservando UID, backend/key e continuidade sem recriar recursos.
4. Na candidata posterior, homologar workflows de referência e operações AWS/Day 2 num EKS descartável apenas com autorização específica do mantenedor: Terraform/OpenTofu, Ansible/SSM e CLI/Bash, exemplos de evento, saúde/idempotência e cleanup. Antes disso, evidência Kind não implica homologação AWS. Não abrir infraestrutura cloud automaticamente pela RFC.
5. Publicar guia bilíngue com YAML completo e didático, documentação de limites e segurança separada, matrizes e evidências sanitizadas no Labs. Atualizar roadmap conforme resultados e decidir a versão candidata pela política de release, sem tratar proposta como funcionalidade lançada.

## 10. Fora do escopo

- Substituir Argo Workflows, EventBridge, broker/fila externa, scheduler do cliente, políticas ou approval engine.
- Inputs arbitrários, comandos shell enviados remotamente, override de identidade, credencial, definição de workflow, código, backend/state ou regras de autorização.
- Garantia universal de exactly-once para sistemas externos, processamento ilimitado, FIFO global, histórico ilimitado do controller.
- Novo motor de eventos nativo, UI nativa, MCP mutável ou ações Backstage.
- Implementar ou homologar AWS nesta etapa de documentação.

# RFC 013 — Platform intent, selective impact and attempt receipts

**Accepted for development · 2026-12-30 UTC · Controller v0.9.0**

Base [v0.8.7](https://github.com/iacstack/iac-stack-controller/tree/2fea7118718dfc63e09d5a1c9036b98c8c3d29af) · [roadmap](https://github.com/iacstack/iac-stack-controller/blob/3ef4576f6629e37d27934b1165a0c1c962f33359/docs/roadmap-v0.9.0-platform-intent.md) · [issue #1](https://github.com/iacstack/iac-stack-controller/issues/1). Contrato de desenvolvimento. Sem disponibilidade declarada.

## 1. Fronteiras e ativação

Um manager, binário, chart e implantação. Apenas o novo reconciliador de composição resolve templates e reconcilia objetos IaCStack. Apenas o controlador de IaCStack decide dispatch, dependências, retry, aprovação técnica, claim e resultado. Os adapters preservam identidades nativas. O workflow resolve fonte e destino, política, plano e operações. Locks e state continuam externos. CLI, GitOps e IDPs são clientes independentes.

| Capacidade | Ativação proposta no chart | Comportamento desligado |
| --- | --- | --- |
| `composition.enabled` | false. Habilitar por lista explícita de namespaces, trust roots e políticas de admissão prontas | Sem credenciais, acesso Git, watch de composições ou escrita de filhas. Instalação direta sem o novo CRD funciona |
| `outputContracts.enabled` | false na migração e por padrão. Habilitar após atualizar esquemas e leitores. Filtro só por aresta declarada | Caminho v1 intacto. Impedir novos filtros. Drenar filtros antes de desligar |
| `history.enabled` | false por padrão. Opt-in por instalação com retenção específica e orçamento de status | Sem novas gravações de recibos. Histórico nativo disponível como antes. Drenar registros antes de retirada |

A instalação de uma capacidade não habilita as outras. Configuração inválida bloqueia a ativação afetada com erro visível. Não iniciar uma versão antiga sobre objetos que dependam das extensões. Manter um cache lógico por kind e eleição de líder. Sem exigência nova de versão Kubernetes para o caminho legado.

**Descoberta.** A plataforma publica um ConfigMap de configuração pública protegido, `iacstack-capabilities` no namespace de instalação explicitamente confiado pelo cliente. `data["capabilities.json"]` tem `schema: iacstack.io/capabilities/v1`, `controllerVersion`, `configRevision`, `composition: v1alpha1|disabled`, `catalog: v1|disabled`, `outputContracts: v2|disabled`, `history: v1|disabled` e `readyUntil` UTC. Projeção emitida pelo líder via update de um objeto pré-criado, somente após conferir CRDs, configuração, caches e admissão das capacidades que anunciar. Renovar a cada 60 s com validade de 180 s. Omitir namespaces, fontes e identidades. `readyUntil` é um timestamp da projeção, não garantia de disponibilidade de um pedido. Para compatibilidade, revisionar o schema quando a semântica mudar, ignorar campos opcionais desconhecidos e rejeitar versões desconhecidas. Nas instalações sem extensões não requerer esse objeto. Validar relógio, revisão, versão suportada, discovery e permissão da operação no destino. O ConfigMap informa capacidade global, jamais concede acesso. Negociação por operação e fallback na seção 6.

## 2. Composição

### 2.1 Recurso, exemplo e versão

`iacstack.io/v1alpha1`, plural `iacstackcompositions`, namespaced, served/storage alpha, subresource `/status`, sem conversão. API independente dos sete kinds que continuam em alpha e beta. Publicar o novo CRD com o chart em diretório opt-in separado de `crds/`, instalado explicitamente pelo responsável pelos CRDs antes da ativação. Sem hook de remoção no uninstall. A CLI gera somente campos declarativos. Exemplo ilustrativo com referências fictícias.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackComposition
metadata:
  name: payments-db
  namespace: payments
spec:
  templateRef:
    name: relational-database
    version: "1.0.0"
    digest: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  parameters:
    size: medium
    dataClassification: sensitive
  suspend: false
```

O digest é obrigatório e vincula o pacote aprovado que o cliente viu. `spec.parameters` é objeto, default vazio. `suspend` é booleano. `spec.teardown` é opcional e restrito conforme 2.5. A autorização de teardown fica separada das atualizações de parâmetros. O schema de `templateRef` exige `name`, `version` e `digest` no formato `sha256:` seguido de 64 hexadecimais minúsculos. O nome da composição é DNS label de até 63 caracteres. A identidade da oferta é imutável no pai. A versão e o digest mudam em conjunto. Schema estrutural com limites e CEL para os campos conhecidos. Preservar conteúdo JSON dos parâmetros para validação estrita pelo Controller. CLI e submissão direta usam validação Strict, recusam campos duplicados e desconhecidos antes do envio. A reconciliação valida o objeto efetivamente admitido. Nunca inferir validade de um parâmetro que um parser descartou.

### 2.2 Catálogo, confiança e renderização

Git é a origem. Uma entrada de plataforma associa nome DNS de até 63 caracteres e SemVer exata estável a origem, commit completo, caminho relativo, digest do pacote, audiences de descoberta e consumo, destinos e perfis permitidos. A chave nome/versão é única na instalação. Imutável após publicação. O índice é governado pelo operador, fora da spec do usuário. Exemplo de índice de origem, configuração de plataforma e sem credenciais, para um pacote já espelhado no volume Git.

```yaml
sources:
  - id: platform
    mode: Mounted
    root: /catalog/platform
    commit: "cccccccccccccccccccccccccccccccccccccccc"
    entries:
      - name: relational-database
        version: "1.0.0"
        digest: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        path: catalog/relational-database/1.0.0/template.yaml
        namespace: payments
        visibility: [payments-public]
        consumeGrant: payments-submitters
        workflows: [governed]
```

O operador vincula `consumeGrant` a grupos e contas nas políticas da seção 2.3. O par nome/versão pode ter várias autorizações para os mesmos bytes. Manter versões anteriores e bloqueios de revisão por todo o uso e recuperação. Reatribuir a versão a bytes diferentes produz `VersionConflict`. Não seguir branch, latest, semver range ou tag móvel.

**Aquisição.** A plataforma resolve em checkout Git de confiança cada tag declarada para o commit esperado e fixa também os commits dos módulos/playbooks/scripts. Publica por GitOps o índice revisado e os blobs por commit. O manager lê arquivos montados read-only por uma sincronização Git existente ou faz GET HTTPS de blob bruto em origem configurada com URL por commit e caminho fixos. Para Git privado, arquivo de credencial projetado apenas para aquela origem, sem LIST em Secrets. Sem git executável no manager distroless, clone arbitrário, execução de hooks, redirecionamento ou URL fornecida pela squad. Limitar hosts e egress, TLS verificado, sem credencial em URL. Montagens sem symlinks de origem ou saída da raiz. Timeout de 5 s, no máximo quatro downloads simultâneos, 256 KiB por pacote, cache LRU de 64 pacotes por digest, backoff de 2 s a 5 min com jitter. Falha usa cache somente para bytes idênticos ainda autorizados. Ausência, revogação ou divergência impede nova materialização. Filhas já ativas seguem sua governança.

Pacote v1 é um arquivo JSON ou YAML em subconjunto JSON, sem anchors, merges, tags especiais, chaves duplicadas, referências remotas ou código. SHA-256 dos bytes Git exatos. Localização convencional `catalog/<name>/<version>/template.yaml`. Commit e digest do template, de cada componente interno e da fonte de cada filha são independentes. O pacote inclui componentes internos já expandidos pela plataforma e seus pins. Reúso entre Golden Paths ocorre na autoria. O formato consumido é uma lista plana, sem interpretador recursivo.

```yaml
apiVersion: catalog.iacstack.io/v1
name: relational-database
version: "1.0.0"
parameters:
  size: {type: string, required: true, enum: [small, medium, large]}
  dataClassification: {type: string, required: true, enum: [internal, sensitive]}
stacks:
  - id: database
    spec:
      sourceRef:
        repository: https://example.org/platform/infra.git
        path: modules/database
        version: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
      workflowRef: {name: governed}
      inputs: {encrypted: true, publicly_accessible: false}
      lifecycle: {deletionPolicy: Retain}
    bindings:
      - {parameter: size, input: size}
      - {parameter: dataClassification, input: classification}
```

- `parameters` aceita string, boolean, integer, number, array e object. Tipos nativos, sem coerção. Aceitar enum homogêneo, limites numéricos, maxLength, pattern RE2, items homogêneos, properties fechadas e required por campo. Rejeitar regra desconhecida, obrigatório ausente, null, número não finito ou inteiro inseguro. Validar default no catálogo e aplicá-lo só na ausência. Não tratar false, 0 ou string vazia como ausência. Validar o resultado após qualquer mapeamento por tabela literal total sobre um enum. Metadados de apresentação limitados a título e descrição em texto.
- Até 32 parâmetros, profundidade 8, strings de valor até 256 caracteres e 32 KiB de JSON canônico. Um binding escreve exclusivamente uma chave top-level livre de `inputs` usando o parâmetro inteiro ou o resultado da tabela. Colisão com literal, segundo binding, override ou inputRef invalida o pacote. Proibido controlar metadata, contas, alvo, backend, repositório, revisão, imagem, workflow, política ou trecho de comando. O workflow valida domínio e destino. Nenhum segredo em entrada pública.
- De 1 a 16 filhas, até 64 arestas, IDs DNS label únicos de até 32 caracteres. Cada spec usa o esquema existente. Proibir `lifecycle.destroy: true` no template. Aceitar essa transição em filha apenas na operação governada do item 2.5. Exigir referência explícita permitida, normalizar `pipelineRef` para `workflowRef` e recusar ambos. Preservar path raiz, tipos, limites e igualdade das versões. No template, `dependsOn[].name` e `inputRefs.*.stack` são IDs lógicos locais. Traduzir ambos uma vez. Exigir destino existente, aciclicidade, output declarado, aresta explícita e `ControllerClaimV1` para inputRefs. O valor só é resolvido pelo fluxo habitual. Nenhuma cópia no pai.
- Pins de fonte Git completos em `sourceRef.version`. A publicação rejeita tag divergente. O workflow confirma o commit efetivo no checkout. Para integração sem revisão imutável verificável, deixar a oferta indisponível neste perfil. A API direta mantém sua política de compatibilidade. Validar envelope e tamanho pelo mesmo código da stack. Revalidar limites após resolver valores dinâmicos.
- Para descoberta, o operador projeta junto do índice um ConfigMap protegido por audience em namespace de plataforma, nome configurado explicitamente no cliente, `data["catalog.json"]`, até 128 KiB. Campos `schema: iacstack.io/catalog/v1`, `configRevision` e `entries[]` com nome, versão, digest, título, descrição, parâmetros, IDs públicos e resumo de dependências permitido. Separar projeções de autoria e de consumo. Somente GET de nomes autorizados por resourceNames. Nenhum acesso ao Git da plataforma, spec privada ou credencial. Validar que a projeção corresponde ao pacote no preflight. Versão ou projeção incompatível bloqueia preview e nova submissão.

### 2.3 Autorização e isolamento

A API persistida não traz a identidade autenticada original. Exigir em namespaces habilitados políticas `ValidatingAdmissionPolicy` e bindings em `admissionregistration.k8s.io/v1` com Fail e Deny, ou manter o recurso desativado. Requisito apenas para este perfil, Kubernetes 1.30+ com suporte efetivo. Configuração gerada a partir de grants aprovados pela plataforma. Nenhum webhook externo ou servidor HTTP adicional.

| Ator | Permissões mínimas e verificação |
| --- | --- |
| Plataforma | Configura fontes, digest, grants, namespaces, perfis, contas, admissão e quotas. Publicador separado de consumidor e revisor. Restringir escrita nos ConfigMaps, RBAC, bindings e namespaces |
| Humano | RBAC create/get e, separadamente, update/patch/delete de composição conforme função. CEL confere `request.userInfo`, namespace autorizado, tripla nome/versão/digest e ação. Autorizar tanto a versão antiga como a nova em upgrade. Sem direito implícito de criar IaCStack |
| GitOps e portal direto | Conta dedicada por domínio de confiança e destino, permitida explicitamente por nome e escopo. Conferir origem Git aprovada no sincronizador. O backend autentica o usuário e aplica grants antes de usar a conta. Autor Git, e-mail, label, requester e annotation não são identidade Kubernetes |
| Manager | Ler composições, atualizar status/finalizer, observar e criar/patch filhas só nos namespaces opt-in. Sem delete genérico de stacks para efetuar o teardown proposto. Demais permissões do runtime existentes preservadas. Conceder CREATE de filhas por Role nos namespaces opt-in, jamais pelo ClusterRole de observação global. Admissão limita CREATE pelo manager ao formato protegido e preserva os updates técnicos legados |
| Operação e evidência | Permissões separadas para RunRequest, RetryRequest, CheckRequest, aprovação, leitura das stacks e acesso a artefatos. Sem grant, claim, patch de status, leitura de Secrets ou capacidade de review herdados |

Validar CREATE, UPDATE incluindo PATCH, DELETE, proteção do finalizer e de `/status`. Proibir ownerReferences de coleta no pai e nas filhas. Separar a regra de manutenção técnica de status/finalizer da regra de edição de spec. A primeira compara oldObject e object, preserva spec e marcas de vínculo e admite só a conta do manager. A segunda valida pares explícitos de identidade/grupo, namespace, oferta, versão e verbo definidos pelo operador. Um grant para um nome não pode escolher outro digest. Exigir que o autor de uma alteração possa administrar a composição inteira no domínio em questão. Negar deletecollection e alterações de ownership por usuários. Uma regra de proteção nas stacks reserva o prefixo `iacsc-`, marcas de propriedade e escrita de spec das filhas ao manager, preservando atualizações técnicas legítimas do reconciliador e a separação de status. Exigir ausência de colisão prévia no namespace antes de reservar o prefixo. Não ampliar permissão para stacks diretas. Acesso por grupo dentro de namespace não isola leitura de objetos por campo. Separar namespaces quando a visibilidade divergir. Para leitura individual, GET nominal e/ou backend autorizado, sem LIST amplo para a squad.

**Ativação segura.** Instalar e validar regras antes de conceder RBAC. Conferir cobertura das duas versões das filhas, configurações de falha, escopos e revisão em leitura viva, realizar provas negativas com identidades de teste. Manager lê apenas políticas/bindings nomeados. Sem grants, binding ou snapshot confiável, nenhuma escrita nova de filhas. Não processar objetos pré-existentes sem readmissão controlada. Em perda da proteção, pausar materialização, revogar acesso de submissão, auditar o intervalo e exigir nova aprovação de origem para objetos sem prova antes de reativar. Uma admissão válida delega uma intenção durável. Revogar o grupo impede novos pedidos e edições, sem cancelar efeitos já aceitos. Para revogar uma oferta, retirar o grant da plataforma e aplicar suspensão governada. Não prometer autorização individual contínua por inferência.

### 2.4 Reconciliação e estado

1. Ler UID, geração, resourceVersion, permissões de destino e pacote fixado. Adicionar `iacstack.io/composition-protection` antes de qualquer filha. Validar todos os componentes, grafo, perfis, pins, restrições e colisões primeiro. Erro estático gera zero writes de filhas. Não confundir validação com execução real.
2. Nome determinístico `iacsc-<id>-<20 hex>`, sufixo SHA-256 de JSON [namespace, UID do pai, ID lógico]. Nunca derivar do parâmetro ou versão. Marcar UID do pai, nome, ID, digest do pacote, revisão e hash do render em anotações protegidas da filha. Sem ownerReference que dispare coleta. O nome sozinho não prova propriedade.
3. Calcular `renderDigest` sobre pacote, destino, UID do pai e specs renderizadas canônicas ordenadas por ID antes da suspensão transitória. Excluir estado observado e timestamps. Guardar também hash individual por filha. Persistir em status do pai a reserva por ID, nome, geração e hash antes do CREATE. Criar inicialmente suspensa. Recuperar resposta perdida por GET e comparação da reserva, marcas, spec normalizada e origem protegida. Fixar UID observado por CAS. Recusar adoção, substituição ou recriação implícita após UID conhecido. Se faltar prova, `OwnershipConflict`. Conferir novamente pai, filha e política antes de cada operação. Usar precondições de UID/resourceVersion, nunca force apply.
4. Após readback do conjunto completo, liberar em ordem topológica respeitando suspend do template e do pai. O reconciliador normal decide readiness. Em update, conferir equivalência, pausar o subconjunto que muda e dependentes necessários, aguardar drenagem, aplicar a revisão validada em suspensão e só então retomar. Não tocar nas filhas equivalentes sem necessidade. Sem transação entre objetos. Falha parcial mantém progresso por ID e não desfaz efeitos automaticamente. Se o pai mudar no meio, parar o plano vencido e reavaliar. Sem reuso de aprovação para intenção alterada.
5. Observar por índice do UID do pai, agregar estado por UID, revisão, geração e condições atuais. Usar watches com filtro de mudanças, sem polling por cliente ou por engine. Máximo de quatro escritas de filhas por passagem, uma transição condicional por objeto, fila limitada por workers, requeue progressivo e resync de recuperação de 5 min. Status até 32 KiB. Sem logs, valores, decisões privadas ou plano.

`status` inclui `observedGeneration`, `template{version,commit,digest}`, `renderDigest`, `phase`, `conditions[]`, `nextAction{code,childID,actor}`, `children[]` ordenado por ID com `id,name,uid,generation,observedGeneration,renderDigest,phase,reason,sequence,observedAt` quando comprovados. Uma reserva sem UID tem fase Reserved. Antes de reservar execução ou Check de uma filha, capturar da própria filha as marcas de revisão gravadas junto da spec. Ao trocar o pacote sem alterar a intenção da filha, atualizar somente as marcas de correlação para tentativas futuras, preservando a reserva ativa. Conditions com estado True/False/Unknown, motivo estável, geração e última transição. `Ready=True` exige correspondência do conjunto completo e prontidão comprovada de todas as filhas requeridas. Mismatch de revisão ou falta de observação resulta em Unknown ou False. Ordenar precedência por Teardown, Blocked/Failed, Suspended, Partial/Stale, WaitingForRequest, WaitingForApproval, Drifted, Progressing e Ready. Não ocultar bloqueios secundários. Para OnDemand, Idle ou recibo individual não atesta convergência. Mostrar espera e última operação separadamente. Expor contagens por fase e motivo enumerado, sem UID, parâmetro ou endereço em métricas.

### 2.5 Ciclo de vida

| Entrada | Efeito permitido | Guarda ou recuperação |
| --- | --- | --- |
| Edição de parâmetros | Revalidar pacote fixado, renderizar e atualizar somente a intenção afetada | Mudança de alvo, modo, chave de state, workflow, IDs, grafo ou política de exclusão bloqueia. Validar no workflow a mesma identidade física. Sem troca silenciosa |
| Upgrade ou rollback explícito | Trocar versão e digest juntos sob permissão específica e preview renovado. Permitir mudanças compatíveis de defaults, bindings e revisão da mesma fonte | Mesma topologia e destino. Demais mudanças exigem migração separada. Restaurar versão anterior é nova intenção sujeita a plano e governança |
| Suspender, cancelar, retomar | Propagar `spec.suspend` e observar a tentativa. Solicitar cancelamento apenas pelo contrato existente quando seguro. Na retomada revalidar a revisão | Não matar operação com claim aceito ou executor sem cancelamento seguro. Rejeição ou perda de evidência impede retry automático indevido |
| Operações Day 2 | Usar as APIs da filha com autorização própria e referência exata. OnDemand exige pedido | Nenhuma operação implícita no pai. Override administrativo excepcional com pai suspenso, controle de mudança e revisão antes de retomar. Divergência bloqueia sobrescrita |
| DELETE normal do pai | Congelar novas escritas de intenção, suspender filhas, drenar e preservar objetos, vínculo histórico e infraestrutura. Marcar como retidas e liberar finalizer do pai após readback | Sem DELETE das filhas ou mudança automática para Destroy, mesmo quando a política delas é Destroy. Retidas continuam protegidas até handover explícito da plataforma. Exibir custo e inventário antes do DELETE |
| Destruição solicitada | Antes do DELETE, operador autorizado faz update isolado com `spec.teardown={mode: Destroy, parentUID, renderDigest}`. Exigir opt-in da oferta, filhas Continuous com política Destroy, revisão materializada e permissões separadas. Bloquear edição concorrente e DELETE durante teardown | Autorizar somente sobre conjunto integral identificado, sem revisão parcial, tentativa ativa ou efeito incerto. Exigir confirmação da última intenção aplicada e compatibilidade técnica do workflow para Destroy antes de iniciar. Congelar conjunto. Um passo por vez, ordem topológica inversa. Revalidar consumidores externos, última intenção aplicada, resolução, locks e aprovação. Usar `lifecycle.destroy: true` das filhas, sem Apply intermediário. Aguardar Destroyed/Verified e fechamento confirmado antes de avançar |
| Falha no teardown | Registrar etapa e manter os objetos. Sem remover finalizers ou reexecutar efeito incerto. Pausar diante de recusa, perda de binding ou dependente externo | Não destruir conjunto misto Retain/Destroy ou OnDemand por esse comando. Drenar e reter para tratamento individual. Após conclusão, preservar filhas Destroyed e recibos até retirada administrativa revisada. Nunca limpar `destroy` para voltar ao Apply |

Durante Destroy explícito, bloquear DELETE via admissão até estado final verificado. Se o pai estiver em deleção inesperada, não iniciar mais destruições. Para filha já Destroyed, preservar seu estado final no DELETE do pai, sem nova edição de spec. O comando de teardown é monotônico, sem remoção ou edição do alvo durante ou após a operação. Não suspender de modo que invalide a prova de Destroyed nem iniciar nova tentativa após conclusão. Encerramento ambíguo requer inspeção. Ausência de filha conhecida não prova exclusão de infraestrutura. Sem adoção automática de filhas retidas por um novo pai com o mesmo nome.

## 3. Output Contracts V2

### 3.1 Dois sinais distintos

O digest v1 de `executionResult.outputs` e o recibo `outputValues` permanecem independentes. O primeiro pode representar uma projeção diferente do mapa de valores. Manter `status.outputEvidence`, `outputs`, `outputPublication` e o contrato de execução legado. Gerar V2 no Controller a partir do mapa público completo validado da **mesma** tentativa depois do Verified. Sem leitura de state, segundo transporte de valores ou nova obrigação para runners antigos.

Exemplo de consumidor. A lista opt-in declara integralmente o consumo observável dessa aresta. Uma plataforma que não possa garantir essa completude mantém o modo amplo.

```yaml
dependsOn:
  - name: network
    checkOnOutputChange: true
    checkOutputKeys: [database_subnets]
inputRefs:
  subnets:
    stack: network
    output: database_subnets
```

Acrescentar `checkOutputKeys` opcional nas duas versões de IaCStack, conjunto de 1–32 nomes válidos de output, sem duplicatas, só com inscrição verdadeira. No máximo 32 chaves somadas nas arestas filtradas de uma stack. Exigir inclusão de todas as referências ao produtor. Uma referência ausente, incompatível ou sem autorização mantém os bloqueios de `inputRefs`. Uma lista ausente não prova consumo vazio. Aceitar inscrição ampla já existente. Validar a declaração no schema onde viável e semanticamente em todo ponto de entrada. Um filtro inválido não concede direito de executar nem relaxa readiness.

O filtro só controla a checagem de impacto. Na normalização de `DefinitionDigest` remover exclusivamente `checkOutputKeys` validado nas dependências, preservando nome, inscrição e todos os outros campos. Provar bytes idênticos para casos legados e manutenção da intenção base durante edição isolada do filtro. Sem adicionar o filtro a `intent` ou recalcular histórico. A geração e a inscrição do alvo são revalidadas separadamente para o Check. Mudar a própria aresta ou o opt-in v1 mantém o comportamento vigente. Não reduzir a prova integral de `inputRefProvenance` antes do claim, mesmo se uma checagem não for necessária.

### 3.2 Identidade, tipos e comparação

- `status.outputContractV2` em IaCStack, `schema: iacstack.io/outputs/v2`. Cabeçalho `producerUID, scopeDigest, generation, revision, resolvedRevision, sequence, workflowUID, intentHash, observedAt, freshness, comparison, eventDigest`. `revision` é a revisão declarada, `resolvedRevision` a efetivamente observada. Omitir qualquer referência restrita, sinalizar indisponibilidade e expor apenas ID/digest seguro. Não publicar credenciais de acesso nem os valores dos bindings. `entries[]` ordenado por chave com `key, type, fingerprint, change`. Até 32 entradas, 16 KiB no total, sem valores.
- Evento elegível apenas para Apply Continuous de base atual, elegível, Ready, Verified, fechamento Confirmed, identidade nativa exata, integração e binding observados e recibo público Collected completo. Conferir UID, geração compatível, revisão, sequência, intenção e definição. `scopeDigest` cobre versão de canonicalização, UID, binding opaco, alias, snapshot de integração e conjunto ordenado de nomes publicados. Comparar revisões sucessivas dentro desse escopo. Troca de escopo estabelece nova referência. Não comparar com stack recriada.
- Fingerprint por chave é SHA-256 de JSON canônico da tupla [`"iacstack.io/output-key/v2"`, escopo, chave, tipo, valor]. Normalizar via as mesmas regras numéricas do contrato nativo, strings preservadas, objetos com chaves ordenadas, ordem das listas significativa, booleano diferente de texto, 1 equivalente a 1.0, zero normalizado, sem números não finitos. Tipos `string, number, boolean, array, object`. Mudança de tipo observada é `TypeChanged` e conta como mudança. Nunca inferir conversão de inputs. Mudança interna de forma altera o fingerprint do objeto inteiro.
- A identidade de evento resume escopo, UID, sequência, workflowUID, revisão observada e fingerprints anteriores/atuais ordenados. Digest por chave não inclui timestamp ou sequência. Nunca calcular digest de segredo ou de valor sensível de baixa entropia. Somente seleção pública explícita, filtro de sensibilidade no runner e visibilidade de status já autorizada. Manter 2 KiB por mapa, envelope total de 4 KiB, sinal de plano Tekton de 2.700 bytes quando aplicável. Sem truncar evidência para obter igualdade.
- Primeira observação comparável = Baseline. Igualdade comprovada = Unchanged. Sem coleta = Unavailable. Produtor defasado = Stale. Chave fora da declaração = Absent. `null` observado na fronteira de coleta é inválido, nunca hash de ausência. Se a origem reduz diferentes erros a Unavailable, apresentar Unknown, sem inventar Null ou Absent. Uma publicação `NoChanges` pode atualizar os dados v1 usados em inputRefs. Não altera a referência Verified V2 nem dispara Check. Falha, Destroy, remoção da declaração, pedido individual ou Check nunca originam um evento V2. Remover fingerprints retirados e limpar em Destroy confirmado. Após lacuna, preservar baseline comparável se ainda autorizada e sinalizar intervalo sem cobertura.

### 3.3 Decisão por aresta e entrega única

| Observação | Classificação do Controller | Única ação automática permitida |
| --- | --- | --- |
| Aresta não inscrita | NotSubscribed | Nenhuma |
| Inscrição ampla sem lista, mesmo se existir inputRef | Unknown para granularidade | Seguir exatamente RFC-008 quando o digest v1 comparável mudar |
| Lista completa e evidência V2 comparável, interseção não vazia | Affected ou TypeChanged | Um Check V2 para o destino elegível, independentemente de quantas chaves mudaram |
| Mesma garantia, interseção vazia | Unchanged | Nenhuma, inclusive se o digest amplo mudou por outra chave |
| V2 indisponível, primeira amostra, escopo mudou ou lista sem cobertura | Unknown, Baseline ou Stale | Fallback v1 somente se houver evento v1 válido e independente daquela tentativa. Primeira amostra V2 por si só não dispara |
| Perfil incapaz de interpretar V2 | UnsupportedProfile | Não enviar V2 ao executor antigo. Usar v1 só se já aplicável, registrar limitação |
| Alvo ou origem substituído, suspenso ou vencido durante dispatch | StaleTarget ou StaleSource | Encerrar sem transferir o pedido ou tentar outra integração |
| Descendente a mais de uma aresta | Possible ou Unknown | Somente análise. Outro disparo depende de evento Verified próprio do produtor intermediário |

**Caminho comum.** No mesmo CAS do resultado consolidar sinais v1 e V2 e um cursor de distribuição por tentativa. Um único distribuidor escolhe uma linha da tabela por UID de destino. Manter a semântica e nomes v1 sem V2. Para V2 estender exclusivamente o enum `spec.upstream.version` de CheckRequest nas duas APIs para `v1|v2`. Manter os campos obrigatórios e `upstream.sha256` como digest do evento V2. Usar a identidade determinística existente `impact-<sha256>` calculada sobre origem e UID destino. A origem V2 completa vem do produtor, não do cliente. Manter `IACSTACK_CHECK.version=v1` para o envelope externo. Autorizar V2 só para perfis de checker revisados explicitamente em allowlist da plataforma por digest de imagem, capazes de interpretar a versão interna. Sem alterar snapshots de execução comuns. O perfil vincula o digest da imagem à capacidade de interpretar V2. Um `upstream.version=v2` requer que a rotina `sourceEvent` reconstrua e confira o evento V2 correspondente. Não exigir que o v1 tenha mudado para validar V2. Usar o ramo v1 original em pedidos v1. Revalidar essa capacidade antes da reserva. Rejeitar upstream v2 sem inscrição válida, autorização e correspondência de evento, inclusive em criação manual.

Antes de criar, procurar também o nome alternativo v1/V2 da mesma publicação e destino se ambos os sinais existirem. Sob disputa, reservar no cursor do produtor via resourceVersion a escolha, UID, geração e nome antes do CREATE. Não recalcular uma escolha já reservada ao recuperar falha. Se houver objeto prévio conferir spec e UID recuperável, divergência é EventConflict. Reler a origem e a inscrição ao reservar o Check e ao validar resultado. Prefixo restrito ao Controller, recibos imutáveis retidos durante dispatch. Para resposta de CREATE perdida, GET pelo mesmo nome e leitura consistente. Antes de emitir o CREATE registrar que a submissão pode ter começado. Se a evidência de uma entrega previamente iniciada sumir, interromper e expor lacuna em vez de repetir uma operação ambígua. No máximo oito criações por passagem, fila 16 e expiração 24 h preservadas. Cursor por nome no namespace, sem promessa de snapshot transacional entre stacks. Mudança de inscrição atrás do cursor aguarda próxima alteração.

**Leitura de impacto.** O Controller projeta `status.dependencyImpactV2` no consumidor por UID do produtor. Usar índice reverso de dependências e o mesmo avaliador da tabela. Projeção assíncrona sem poderes de dispatch. Cada registro inclui `sourceName, sourceUID, sourceSequence, sourceRevision, eventDigest, targetUID, targetGeneration, assessment, reason, changedKeys, checkState, checkRef, observedAt` conforme disponível. Até 32 origens e 16 KiB por stack, ordem determinística, `partial=true` em excedente. Sem truncar o conjunto realmente avaliado para dispatch. Uma mudança de origem ou alvo invalida o registro. Mostre Requested só com readback do pedido exato. Estados posteriores vêm do pedido autorizado. Nunca escrever no status do produtor uma lista privada de consumidores.

A consulta do grafo reverso continua informando exposição possível no namespace. A CLI usa o percurso já existente com os vereditos de aresta observados. Clientes podem exibir topologia declarada e relações observadas, sem recalcular comparação de chaves, inferir efeito transitivo ou completar uma projeção ausente. Para um caminho A → B → C, uma mudança em A pode pedir Check em B. Nem mesmo ChangesDetected em B pede Check em C. Só uma nova publicação elegível de B pode fazê-lo. Sem claim, Apply, mutação de state ou relaxamento de política/identidade do checker.

## 4. Histórico operacional limitado

### 4.1 Persistência e correlação

Adicionar `status.executionHistory` opcional em IaCStack alpha e beta. Usar o mesmo escritor e CAS do status da stack. Uma janela por UID resolve a consulta recente sem exigir permissão de LIST no namespace do motor. O histórico nativo e os pedidos retidos continuam disponíveis para diagnóstico. Não há banco, objeto por evento, fila externa, novo CRD ou índice global. A autorização de leitura é a da própria stack. Esta solução não oferece isolamento por campo nem arquivo após a exclusão da stack.

| Campo | Contrato da proposta `iacstack.io/history/v1` |
| --- | --- |
| Janela | `schema, stackUID, nextOrdinal, evictedThrough, coverageStartedAt, partial, items[]`. Ordinal local monotônico de fechamento, distinto de sequence e retry. Mais recente primeiro na leitura |
| Chave | `id` estável dentro de stackUID. `run-<sequence>` para tentativa reservada de execução, `check-<requestUID>` para Check reservado. Não atribuir ao Check uma nova sequência do scheduler de Apply |
| Origem | `operation, trigger, origin, requestRef{kind,name,uid}, sequence, attempt, baseSequence, generation, intentHash, revision, resolvedRevision`. Registrar o que existia na reserva e evidência posterior vinculada a ela |
| Motor | `engine, nativeRef{apiVersion,kind,namespace,name,uid}, integrationDigest`. UID do Workflow ou PipelineRun e referências de etapa somente quando observados. Resultado nativo e funcional em campos separados |
| Composição | `composition{namespace,name,uid,childID,templateVersion,templateDigest,templateCommit,renderDigest}` congelado no momento da reserva via vínculo protegido. Tentativas diretas omitem o campo. Não buscar retrospectivamente no pai atual |
| Finalização | `scheduledAt, startedAt, finishedAt, observationEndedAt, recordedAt, expiresAt, closure, outcome, reason, nativePhase`. UTC RFC3339. Não preencher tempo de término se a observação terminou sem confirmação |
| Evidências opcionais | `policy{decision,revisionDigest}, approvalRef{uid,decision}, evidenceRefs[]` com tipo permitido, ID opaco e digest observado. Até quatro referências. Nenhum valor de autorização, claim, plano, state, log, entrada, saída, segredo, URL assinada ou texto livre |

`status.execution` e `status.check` permanecem as observações vivas. Congelar contexto da composição na reserva, fora do envelope e do hash de intenção. Na transição para `Confirmed`, `Unknown` encerrado ou `NotStarted` com reserva encerrada, acrescentar no mesmo update de status o recibo imutável daquela tentativa. Para Check, usar o CAS de conclusão de `status.check` com o UID reservado, inclusive ao perder CheckRequest. Eventos rejeitados antes da reserva continuam nos pedidos existentes. Recuperar referências apenas da tentativa vinculada. Retry fecha a anterior e gera outra sequência. Rejeição humana, Deny, cancelamento, perda de execução e resultado incerto mantêm os motivos originais. Interrupção não é prova de ausência de efeito.

Cobrir todos os caminhos de terminalização, inclusive falha anterior à submissão, RunRequest, drift periódico mutável e read-only, Check explícito e automático, cancelamento, destroy e falha após claim. Em `Reconciler.report`, transições diretas de status e substituição da reserva, comparar estado anterior e próximo antes de persistir. Não permitir que a próxima reserva apague uma transição terminal observada. Deduplicar por chave e marca de gravação na reserva terminal. CAS conflitante relê, nunca reaplica a infraestrutura. Repetir a mesma observação não grava item, não renova TTL e não ressuscita recibo expulso. Divergência para a mesma identidade marca lacuna sem alterar o primeiro recibo. Uma atividade perdida e ainda não encerrada permanece incerta. Sem backfill na ativação, nem a partir de timestamps de Conditions.

### 4.2 Retenção e custo

- `history.maxEntries` default 16, faixa 1–32. `history.maxAgeHours` default 168, faixa 1–720. Teto por recibo 3 KiB, janela 48 KiB de JSON compacto incluindo índices. Vence o primeiro limite. Remover primeiro expirados, depois ordinais mais baixos. Rejeitar configuração inválida antes da ativação. Um novo TTL menor entra em vigor prospectivamente com limpeza antecipada explícita e revisada, sem estender prazos existentes.
- Só campos allowlisted. Para metadados extensos, preferir UID e digest de referência opaca, sem cortar identidades até ficarem ambíguas. Se um recibo não couber, usar registro mínimo inequívoco com `partial=true` e motivo. Sob falta de espaço no objeto, descartar projeções opcionais mais antigas, emitir `HistoryGap` e contador agregado. Nunca sacrificar claim, fechamento, segurança ou recuperação para salvar telemetria. Rejeição por tamanho comprovada permite nova tentativa do update reduzido após releitura. Erro ambíguo exige verificar o CAS anterior antes de prosseguir.
- Limpeza no próximo commit ou requeue na expiração mais próxima. Reconstruir fila pelos objetos observados após restart. Limitar a uma atualização de expiração por stack por passagem. Em instalação saudável, meta de remoção em até 5 minutos depois de expirar. Leituras do cliente filtram expirados imediatamente. Kubernetes pode ainda retornar bytes durante indisponibilidade do Controller. Não oferecer garantia de apagamento físico em backup. Exibir `evictedThrough` e lacunas sem identificar dados eliminados.
- Após remoção dos objetos nativos, o recibo ainda existe até a expulsão. Retain do pai mantém as filhas e os recibos delas. Destroy confirmado com filha presente é consultável. DELETE da própria IaCStack ou namespace encerra a janela. Se houver obrigação de conservação além desse limite, exportar antes por mecanismo autorizado externo do ADR 0026. A remoção de um artefato não altera o resultado registrado.
- Custo máximo adicional por stack para estas três projeções é 80 KiB, além dos campos transitórios limitados de reserva. Medir bytes totais persistidos, tráfego de watch, atualizações, memória e fila em HA. Prever margem para o objeto base e erros de tamanho. Sem atualização contínua de idade ou métricas por UID.

### 4.3 Consulta e paginação

Usar o mesmo prefixo Kubernetes para `iacstackcompositions` (somente v1alpha1) e `iacstackcheckrequests` (alpha e beta). GET de `/apis/iacstack.io/{v1alpha1|v1beta1}/namespaces/{ns}/iacstacks/{name}` com verificação de UID. Para uma composição, GET do pai e apenas das filhas autorizadas por nome e UID, filtrar pelo vínculo congelado com o pai e revisar a geração do conjunto. Não duplicar recibos no pai. Sem pai vivo, usar a consulta individual com o UID conhecido. Em inventário autorizado, usar LIST Kubernetes com `limit` e `continue` nativos por namespace, sem prometer seletores de campos de status. Não enumerar primeiro para depois autorizar.

A API entrega a janela inteira limitada por stack. Paginação de tentativas é uma projeção de leitura da CLI/cliente, sem endpoint adicional. Default 10, máximo 32, ordenar por recordedAt decrescente, UID e ordinal como desempate. Cursor opaco versionado com escopo, revisão da janela, último item e digest do conjunto de UIDs permitidos. Reautorizar cada página, validar limites e não confiar no conteúdo do cursor. Alteração de conjunto, retenção ou janela invalida cursor com `PageChanged` e orienta recomeçar. Para uma composição de 16 filhas, no máximo 512 itens antes da paginação. Emitir partial sem contagens de recursos proibidos. `Expired` só com prova de prazo ou expulsão conhecida por ordinal, `Unavailable` para ausência sem prova, `Forbidden` para negação. Um nome reutilizado com UID diferente resulta em `IdentityChanged`. A falta de autorização nunca vira consulta a outro escopo.

## 5. CLI e experiência da API

Novas formas de `kubectl iacstack`. `-n` obrigatório para um destino concreto nos exemplos. Nunca escolher outro cluster em erro. Operações de leitura aceitam `-o json`. Manter help, stdout, stderr, códigos e formato de todos os comandos legados sem flags novas, incluindo `history`, `impact`, `status --sequence` e `status --legacy`.

```text
kubectl iacstack catalog list -n payments --catalog payments-public
kubectl iacstack catalog describe relational-database --version 1.0.0 -n payments --catalog payments-public
kubectl iacstack composition generate payments-db --template relational-database --version 1.0.0 --catalog payments-public --parameters-file params.json -n payments -o yaml
kubectl iacstack composition validate -f request.yaml --catalog payments-public -n payments
kubectl iacstack composition preview -f request.yaml --catalog payments-public -n payments -o json
kubectl apply --server-side --dry-run=server --validate=strict -f request.yaml -n payments
kubectl apply --server-side --validate=strict -f request.yaml -n payments
kubectl iacstack composition list -n payments
kubectl iacstack composition describe payments-db -n payments -o json
kubectl iacstack impact network --outputs -n payments -o json
kubectl iacstack history network --receipts --limit 10 -n payments -o json
kubectl iacstack history network --receipts --attempt run-42 -n payments -o json
kubectl iacstack composition history payments-db --limit 10 -n payments -o json
```

- Catálogo e capacidade usam namespace de instalação fixado pela configuração de confiança, nunca o indicado em dados do pedido. `--catalog` identifica uma projeção permitida. Generate produz um manifesto e exige digest resolvido. Validate verifica os parâmetros contra schema publicado. Preview mostra intenção, digest, destino e resumo autorizado dos IDs lógicos. Informar `validationScope=PublicSchema`. Não prometer nomes antes do UID, validação do backend, reserva ou plano real. Dry-run do servidor não substitui reconciliação. O primeiro apply acima é simulado, o segundo é exemplo de escrita futura autorizada. Em GitOps, o mesmo YAML segue à revisão em lugar do apply direto.
- `composition describe` reporta a fase, motivo, próxima ação e referência de filha. Conteúdo sujeito ao GET do pai, sem buscar automaticamente detalhes privados das filhas. Exemplo de bloqueio, “Aguardando aprovação da etapa database. Revisor deve abrir a revisão vigente da stack autorizada.” Mostrar próximo comando apenas com escopo e identidade confirmados. `composition list` usa paginação Kubernetes. As novas formas de consulta de histórico aceitam `--limit`, `--continue` e `--attempt`. Exigir `--child-id` para uma tentativa de composição.
- JSON aditivo opt-in com `schema`, `namespace`, `uid`, `observedAt`, `partial`, `items[]` e `nextCursor` se aplicável. Schemas `iacstack.io/composition-view/v1`, `iacstack.io/impact/v2` e `iacstack.io/history-view/v1`. No impacto, preservar separação entre `depth`, `assessment`, `reason` e `checkState`. Em histórico, atividade em `live`, recibos em `items`, disponibilidade atual de evidências em `availability` separada dos bytes históricos. Nunca oferecer aprovação com base em recibo antigo.
- Códigos novos compatíveis com a convenção atual. 0 resposta válida inclusive parcial explicitamente marcada, 2 argumento/schema inválido, 3 rejeição funcional, 4 timeout, 5 erro operacional, acesso necessário negado ou versão incompatível. Falha na identidade raiz impede resposta parcial com dados de outro UID. Sem segredos no stderr, exemplos ou métricas.

## 6. Contrato de integração para Backstage v0.5.0

Referência de intenção do consumidor [PR #19](https://github.com/iacstack/backstage-plugin-iacstack/pull/19), head `c1ca7c596baeba5c4a5edb633bd305a4d054ee3d`. Esta seção é o handoff proposto ao Designer do plugin. O contrato é a API Kubernetes versionada, sem dependência do executável CLI ou de integração SCM no Controller.

| Combinação observada | Escolha antes de submeter | Leitura após submissão |
| --- | --- | --- |
| 0.8.5 homologada no consumidor | Fluxo direto legado explícito, alpha, workflowRef. Manter os vínculos tipados suportados | Jornada antiga e apenas evidência existente. Sem prometer os três contratos |
| 0.8.7 homologada no consumidor | Continuar caminho direto. Beta ou alias apenas com suporte provado do cliente e servidor | Evidência v1, objetos retidos e pedidos, com suas limitações |
| 0.9.0 compatível, capacidades parciais | Verificar versão, ConfigMap fresco, schemas, perfil de destino e permissão por recurso separadamente. Ofertar só a função disponível | Continuar mostrando a parte comprovada. Uma extensão indisponível não apaga a outra |
| 0.9.0 com as três capacidades | Um pedido de Composition ou caminho direto escolhido explicitamente. Uma intenção por submissão | Correlacionar pai e filhas, projeções V2 e recibos conforme UID e permissão |
| Ausente, desconhecida, expirada, acesso negado ou cluster trocado | Bloquear modo novo com diagnóstico. Não adivinhar versão só pelo CRD instalado | Reconsultar a identidade original. Não criar stacks diretas, mudar de versão para escrever, repetir submissão ou tratar como sucesso |

**Autoria.** Mapear a oferta revisada para o documento de catálogo v1. Campo exposto → parâmetro tipado, valor fixo → input literal, escolha → enum, output → inputRefs + dependsOn, etapa → ID estável, release → versão e commit fixados. Campos dinâmicos sem representação segura, interpolação ou fonte mutável mantêm a oferta no caminho anterior até revisão. Revisar diff de render na plataforma, com a fixture [VPC → EC2 → NGINX](https://github.com/iacstack/backstage-plugin-iacstack/blob/2e4bdd2b914945a05d9ff118677da51cb0d43c58/docs/golden-path-085.md). Não converter stacks vivas em filhas. No novo modo o plugin não resolve outputs nem renderiza objetos técnicos.

**Entrega e readback.** Vincular preview à identidade do solicitante autenticado no host, grupos autorizados, cluster permitido, namespace, nome, transporte, tripla do template e digest da spec canônica. Revalidar no submit. Não guardar os parâmetros no journal. A prova de preview é interna ao backend, vinculada à identidade e com prazo limitado. Não publicar digest de entradas sensíveis. Identificador idempotente do portal, tarefa, PR/MR e sincronização permanecem no journal externo. Em GitOps confirmar o objeto admitido pelo destino confiável e a revisão entregue. Em modo direto usar CREATE nominal no endpoint de composição com identidade autorizada. Sem upsert em conflito. Persistir externamente UID e geração retornados. Timeout, 409 ou perda de resposta exigem readback e prova de correlação de entrega autenticada com destino, nome, digest e UID quando conhecido. Igualdade de nome/spec ou label sozinha não prova origem. Se não for demonstrável, manter AwaitingReceipt ou Unknown e encaminhar para inspeção. Nunca enviar outro formato.

**My Requests.** O backend autoriza proprietário e grupo antes de cada consulta, contagem, cache, página ou link. Revalidar revogação por destino. Manter chave de cache com escopo autorizado e revisão. GET nominal do pai após admissão. Condições e resumo contêm dados públicos do mesmo domínio da composição. GET separado de cada filha permitida, conferir UID e vínculo. Requisições de detalhes dependem de autorização própria. Nunca conceder Operations, review ou acesso geral ao namespace para seguir o pedido. Sem prazo de frescor válido, mostrar última observação datada e marcar Stale. Não tratar entrega, aprovação, sucesso de mecanismo ou uma filha Ready como convergência do conjunto.

**Studio, Operations e Change Review.** Mostrar vereditos da seção 3, inclusive Unknown, sem deduzir consumidores por conta própria. Timeline de execução por recibo e referência autorizada da seção 4. Links apenas por identificadores e destinos de confiança, sem copiar artefatos ou valores. Buscar a revisão viva e o plano exato para decidir pelo contrato atual. Recibo histórico não autoriza alteração.

**Interoperabilidade.** Publicar na implementação vetores versionados de capability ativa/desativada, template, request, status parcial/completo, evento seletivo, cursor vencido, tentativa e falhas de autorização com checksums. Comparar as mesmas fixtures em ambos os projetos. O plugin qualifica sua instalação separadamente em 0.8.5, 0.8.7 e runtime real 0.9.0, GitOps e direto, múltiplas squads e acesso revogado. Até lá não anunciar suporte integrado. Sem escrita no repositório do plugin ou obrigação de lançamento conjunto.

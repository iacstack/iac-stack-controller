# RFC-008 — Impacto e checagem de dependências

Implementação em desenvolvimento junto às [janelas e retry](rfc-005-change-windows.md) e ao [adapter Tekton](rfc-007-tekton-engine.md). A versão pública v0.5.0 continua sendo a referência. Consumidores [Backstage](rfc-004-backstage-integration.md) e [MCP](rfc-006-mcp-integration.md) têm ciclo de qualificação próprio.

## Escopo da consulta

`kubectl iacstack impact producer -n team [-o json]` exige GET do alvo e LIST de IaCStacks no namespace. O comando compara o UID lido com a lista, percorre o grafo inverso de `dependsOn` e ordena pela menor distância e pelo nome. Cada linha inclui UID, geração, estado observado e, quando disponível, o último binding opaco. Arestas de profundidade 1 são diretas. Um nome ambíguo fica de fora e uma substituição da raiz invalida a consulta. A saída sinaliza ciclos e referências ausentes. Sem acesso à lista a consulta falha. O cliente nunca tenta outra identidade ou escopo.

```json
{"namespace":"team","assessment":"Possible","cycle":false,"partial":false,
 "target":{"name":"producer","uid":"a","generation":2,"depth":0,"direct":false,"state":"ready"},
 "descendants":[{"name":"consumer","uid":"b","generation":1,"depth":1,"direct":true,"state":"ready","binding":"local"}]}
```

A consulta identifica exposição possível. Não analisa HCL, valores ou acesso real a outputs. A prontidão e a ordem de destruição continuam seguindo o grafo do namespace.

## Sinal e inscrição

```yaml
spec:
  dependsOn:
    - name: producer
      checkOnOutputChange: true
```

A ausência do booleano mantém o comportamento anterior. A plataforma escolhe uma projeção pública, estável e relevante para as arestas inscritas. Todos os assinantes diretos recebem mudanças da mesma projeção v1. Ela deve excluir segredos, dados de baixa entropia sensíveis, timestamps e ruído de serialização. A plataforma controla origem, algoritmo e canonicalização. O workflow de confiança lê o contrato efetivamente publicado **depois** de verificar o apply. Exemplo para bytes públicos canônicos, com UID fornecido pelo motor:

```sh
fingerprint=$(sha256sum /verified/public-contract-v1 | cut -d' ' -f1)
iacstack result --outcome Verified --outputs-sha256 "$fingerprint"
```

O resultado contém apenas `outputs.{version,sha256,workflowUID}` além do envelope existente. Nenhum output é replicado. A validação de intenção, integração, resolução, autorização e resultado continua a cargo do controller. A confiança na origem do digest depende da integração e do controle de escrita no motor. Uma hash declarada pelo usuário em inputs ou anotações não é evidência.

Somente um Apply contínuo Verified atual, com UID observado, pode atualizar `status.outputEvidence`. O primeiro digest da mesma stack, binding, alias e snapshot de integração estabelece a referência. O mesmo digest não dispara. NoChanges, origem individual, ausência de prova, troca de UID ou resultado incerto não emitem sinal. A comparação usa a última referência comprovada. Trocar o significado da projeção exige trocar o registro da integração e estabelecer outra referência. Não há replay retroativo por instalação.

O registro do evento compartilha o CAS de Verified. Enquanto houver `dispatchPending`, o reconciliador processa até oito inscritos diretos por passagem em ordem de nome e grava o cursor somente depois de CREATE ou leitura do objeto existente. A identidade `impact-<sha256>` combina a evidência de origem com o UID do destino. O spec fixa origem, geração, revisão, hash de intenção, workflow, UID, sequência, versão e digest, além da identidade de destino, geração, anotação de revisão, intenção, alias, hash de integração e hash de resolução disponível. O conjunto de inscrições é o observado a cada passagem, sem snapshot transacional entre recursos. Uma inscrição criada atrás do cursor aguarda a próxima mudança. Conflito de spec é visível em `dispatchReason`. Uma origem superada deixa diagnóstico StaleSource. Não se transfere um pedido para outra revisão. Um reinício pode reler o cursor e encontrar o mesmo pedido. Preserve os recibos até concluir a distribuição.

## Pedido individual

```sh
kubectl iacstack check consumer --name inspect-42 -n team -o json
kubectl get iacstackcheckrequests.iacstack.io inspect-42 -n team -o json
kubectl iacstack status consumer -n team -o json
```

`IaCStackCheckRequest` é namespaced, com spec imutável e somente `operation: Check`. A CLI captura a revisão atual. Um cliente de API pode exigir uma determinada geração e revisão copiando os hashes observados apenas quando o alvo coincide. O prefixo `impact-` é reservado aos eventos com origem revalidada. Repetir o mesmo nome e spec recupera o mesmo UID. Exemplo esquemático, substitua os hashes pelos valores atuais de `status.capabilities`.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackCheckRequest
metadata: {namespace: team, name: inspect-42}
spec:
  operation: Check
  stackRef: {name: consumer, uid: b, generation: 1, revisionAnnotation: ""}
  alias: window-probe
  intentHash: "<64 hex>"
  integrationHash: "<64 hex>"
  resolutionHash: "<64 hex>"
```

O recibo contém fase, razão, eventID, identificadores da tentativa nativa e encerramento observado. A stack resume a última reserva em `status.check`. O slot coalescente e o histórico limitado de RunRequest mantêm sua semântica. Nenhum deles é usado para simular uma checagem. Não há coalescência de eventos distintos. A fila lógica admite até 16 pedidos pendentes por UID, ordenados por criação e nome. Excesso recebe QueueFull e espera sem reserva expira em 24 horas. Limite também o número de objetos da API com quota. A listagem da fila tem custo proporcional aos pedidos retidos no namespace.

O controller revalida a inscrição, a origem atual Verified, o alvo contínuo em Apply, a integração, suspensão, dependências, resolução e conclusão observada. A reserva em `status.check` usa resourceVersion da própria stack em competição com o scheduler. Somente o vencedor da atualização Accepted do pedido pode criar a execução. Se perder a confirmação de criação ou identidade, bloqueia sem reenvio. StaleTarget, StaleSource, InvalidSubscription, UnsupportedTarget, UnsupportedIntegration, UnsafeCheckIdentity e ExecutionMissing exigem inspeção e, se necessário, **outro** pedido após correção. Uma invalidação posterior pode deixar o processo isolado terminar sem aceitar sua evidência. Não há transação entre stacks, conta de serviço e motor.

## Isolamento e autorização

O controller monta um Workflow ou PipelineRun inline com uma única etapa `/iacstack-check`, imagem por digest e deadline de cinco minutos. Entrega `IACSTACK_CHECK` em base64 de JSON v1, com spec, resolução, requestUID e eventID. O UID nativo vem em `IACSTACK_WORKFLOW_UID`. O runner escreve em `CHECK_RESULT` um JSON com requestUID, eventID, workflowUID e outcome NoChanges ou ChangesDetected. A observação requer identidade, perfil e sucesso nativo. Em Tekton verifica também proprietário e TaskRun. O [exemplo offline](../../examples/dependency-impact/iacstack-check) compara a compatibilidade de um contrato sintético. Uma integração real exige uma fonte de leitura autorizada. Ausência de dados deve falhar em vez de afirmar NoChanges.

Registro opcional em um alias com namespace de execução fixo:

```yaml
check:
  image: registry.example/team/inspector@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
  serviceAccountName: checker
  serviceAccountUID: "<UID observado>"
  executorServiceAccountName: check-executor
```

Omita `executorServiceAccountName` em Tekton. Argo usa um executor separado com acesso apenas aos resultados. No Kind com Argo v4.1.7 o executor requereu o Secret de token convencional da conta do executor. Verifique que o volume está ausente no contêiner principal. Em produção, restrinja e rotacione esse token conforme a instalação ou mantenha o perfil desabilitado. Defina `automountServiceAccountToken: false` na conta do check. O controller lê apenas a conta cadastrada por nome e recusa UID divergente, montagem habilitada ou Secrets associados. Helm gera esse GET, instalações manuais devem reproduzi-lo. Veja [Kubernetes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/), [Argo](https://argo-workflows.readthedocs.io/en/latest/security/) e [Tekton](https://tekton.dev/docs/pipelines/podtemplates/).

Uma imagem pinada, executor de confiança, controle de admissão e isolamento de rede são pré-condições. Impeça injeção de credenciais, metadata de nuvem, troca da SA, workloads arbitrários, sidecars e acesso de escrita inclusive a claims, stacks, aprovações e backends. O controller não prova via RBAC a ausência de privilégios externos. Sem esse isolamento mantenha o perfil ausente. Não há fallback para Apply. Delegue somente GET da stack e CREATE/GET do pedido. O apiserver autoriza CREATE no namespace, sem filtrar spec por stack. Use admissão para escopo menor e para reservar o prefixo automático ao controller. Mantenha status, patch, exclusão e impersonação fora da identidade operacional.

ChangesDetected é diagnóstico, sem atualização de spec, concessão de claim, evento transitivo, remediação ou alteração de janela. Remediar continua dependendo de operação governada ou de drift periódico sujeito à [RFC-005](rfc-005-change-windows.md).

## Aceite pendente

Qualificar políticas reais de admissão e rede, concorrência e falhas entre CAS e CREATE, limite de fila e retenção sob carga, revisão durante distribuição, perda de objetos e mudanças de integração, ambos os motores e leitura pelos clientes. O [handoff](rfc-005-007-development.md) delimita a evidência de desenvolvimento.

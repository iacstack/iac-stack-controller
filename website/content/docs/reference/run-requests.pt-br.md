---
title: Pedidos individuais de execução
description: OnDemand, precondições imutáveis, limites da fila e consulta segura.
weight: 15
---

**Disponível na v0.5.0.** Este é o contrato da RFC-003; a v0.4.0 não implementa pedidos individuais. Para aprender começando pelo workflow, siga [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}). Esta referência explica o pedido e o que a plataforma precisa proteger.

## Cadastre uma vez, peça separadamente

`Continuous` continua sendo o padrão. `spec.reconciliation.mode: OnDemand` registra a definição sem executar na criação, edição ou por tempo. Uma definição válida e elegível aguarda em `Idle`; isso não significa Verified ou ausência de drift. OnDemand rejeita intervalo/cron de drift, `lifecycle.destroy: true` e `deletionPolicy: Destroy`. A exclusão retém a infraestrutura. Suspensão e dependências continuam impedindo novas tentativas.

Inputs temporários são limitados por um **mapa** de regras para inputs string já declarados:

```yaml
inputs:
  instance_id: local-a
  operation: verify
allowedOverrides:
  instance_id:
    pattern: 'local-[ab]'
    maxLength: 7
  operation:
    enum: [install, verify]
```

Cada regra exige enum, pattern ou ambos; quando presentes, ambos valem. Pattern compara o valor inteiro. maxLength pode reduzir o limite, mas não basta sozinho. Sem allowlist, nenhum override é permitido. A spec permanece intacta; o próximo pedido sem overrides usa os valores base.

## Envie e acompanhe uma identidade

Use o plugin candidato com a mesma identidade Kubernetes para ler a stack e criar o pedido estritamente:

```bash
kubectl iacstack run local-day2 --name install-a -n day2-operations \
  --input instance_id=local-a --input operation=install
kubectl iacstack request install-a -n day2-operations -o json
kubectl iacstack requests -n day2-operations --stack local-day2 --phase Running
```

O nome explícito é a chave idempotente **enquanto o registro existir**. Repetir o nome só funciona se toda a spec imutável e as precondições atuais coincidirem. Payload/precondições diferentes são Conflict; a CLI nunca altera nem substitui o registro. Resolva uma resposta incerta consultando/repetindo aquele nome, sem inventar outra operação.

A CLI captura esta estrutura; um manifesto manual precisa dos valores atuais reais:

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackRunRequest
metadata:
  name: install-a
  namespace: day2-operations
spec:
  stackRef:
    name: local-day2
    uid: REPLACE_WITH_CURRENT_STACK_UID
    generation: 1                 # Geração observada real; inteiro positivo obrigatório.
    revisionAnnotation: ""        # Anotação atual exata; omitido significa vazio.
  runtimeOverrides:
    instance_id: local-a
    operation: install
```

Use `kubectl create --validate=strict -f request.yaml`. Namespace, UID da stack, geração e anotação exata `iacstack.io/revision` fixam a definição; um pedido antigo não acompanha uma stack substituta. Anotação ausente exige vazio, nunca qualquer revisão. Toda a spec é imutável. Validação estrita recusa campos estruturados desconhecidos; outras rotas Kubernetes podem removê-los. O controller valida as chaves/valores preservados antes da reserva.

## Leia o resultado, além da submissão

| Visão | Significado |
| --- | --- |
| Submitted/Pending | Gravado ou aguardando observação; sem grant nem resultado. |
| WaitingForDependencies / WaitingForExecution | Retido antes da admissão. |
| Accepted | Reserva na Stack existe; UID do Workflow pode ser desconhecido. |
| Running | Execução observada, possivelmente aguardando política ou aprovação humana. |
| Succeeded / Failed / Cancelled | Resultado da operação vinculada, com horários conhecidos. |
| Rejected / Expired | Sem reserva de execução; consulte o motivo limitado. |
| Blocked | Investigue; vínculo perdido pode deixar encerramento desconhecido e finishedAt ausente. |

`request`/`requests` mostram referências, digests e estado observado, sem valores de inputs, mensagens livres de eventos ou atores declarados. Precisam de leitura de pedidos, sem acesso a Argo/state. `requests` também aceita `-A` e `-o json`. Exit `0` é resposta válida, inclusive diagnóstico desconhecido/pendente; `2` é argumento inválido; `5` é falha operacional/API. Forbidden e NotFound são distintos. Leituras são snapshots, não observação atômica de pedido, Stack e Workflow.

`status STACK -o json` pode incluir `execution.runRequest` da tentativa atual vinculada. Seu campo `request` continua descrevendo o slot separado de reconciliação. Sucesso individual registra `RunSucceeded`/Idle e o resultado do pedido; não marca a stack base globalmente Verified nem atualiza seus horários globais de convergência/drift.

## Fila e retenção

O controller admite 100 pedidos elegíveis **ainda não aceitos** por Stack; o ativo já aceito não conta. Ordena pelos horários de criação do servidor, nome e UID, rejeitando excedentes como `BacklogLimit` sem Workflow. Pedido não aceito expira após 24 horas como `RequestExpired`; isso não é timeout da execução. A observação é assíncrona. Não há promessa de FIFO global, broker de eventos ou processamento ilimitado.

Retenha registros terminais conhecidos sob política da plataforma; não há exclusão automática instalada. Excluir e recriar um nome gera outra UID e encerra a deduplicação daquele registro. Operações externas precisam de idempotência/recuperação além dessa duração. Excluir um pedido não revoga instantaneamente outros objetos: antes do claim o controller pode cancelar pela reserva da Stack; após o claim acompanha aquela operação. Blocked com encerramento desconhecido exige investigação antes de GC.

## Permissões e contrato do runner

A criação pertence inicialmente aos mantenedores; o chart não instala Role genérico de solicitante. RBAC Kubernetes `create` com resourceNames não limita qual Stack um pedido novo referencia. Antes de delegar, estabeleça namespace isolado, integração confiável que autoriza alvos ou admission testado. Acesso apenas a pedidos não é autorização do alvo nem aprovação de negócio; campos de ator enviados pelo cliente não autenticam ninguém.

Pedidos individuais nos dois modos exigem integração com `contract.authorization: true` e CLI v0.5.0 no runner. Defina `IACSTACK_WORKFLOW_UID` como Argo `{{workflow.uid}}` no Pod do claim. Valide o cadastro do alvo, preserve identidade/contexto da ação, peça autorização e obtenha o claim correspondente antes de alterar. Um pattern válido não concede permissão no alvo. Credenciais/backend/código/workflow/política/destruição ficam fora dos overrides.

Limites: 32 regras/entradas; chaves ASCII 1–64; valores com até 256 caracteres Unicode sem controles; enum 1–16; pattern RE2 de valor inteiro 1–128; total de chaves/valores 8192 bytes UTF-8 conferido pelo controller. Qualquer entrada inválida recusa o pedido inteiro. O [contrato completo da API](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md) detalha as regras. Veja [segurança dos workflows]({{< relref "/docs/tutorials/secure-workflows#individual-operations" >}}) para domínio, claim e recuperação. Atualize Controller/CRDs/runner compatíveis; Helm não atualiza CRDs instalados automaticamente.

## Observações de campo no EKS v0.6.0

Use um runner compatível com o controller: o runner v0.4.0 testado rejeitou o envelope de intenção mais novo, enquanto o v0.6.0 concluiu uma request sem overrides como `Succeeded / NoChanges`. Uma chave de override não declarada foi rejeitada como `InvalidOverrides`; somente inputs existentes explicitamente permitidos podem ser sobrescritos. Uma execução GitOps subsequente foi observada após uma request com falha e após uma request bem-sucedida sem mudanças. Não presuma um workflow por request nesta versão. Consulte diretamente o recurso da request e preserve a referência do workflow para diagnóstico; `DERIVED_REQUEST` no status da stack refere-se a outro slot de request. A entrega externa via EventBridge não foi testada nesta sessão.

## Prévia da v0.7

Um plano confirmado sem mudanças preserva a base já verificada. Uma falha confirmada antes do claim continua visível. Se o apply usou valores diferentes da base, o controller volta a reconciliar a declaração. Investigue resultados incertos antes de tentar recuperar. A chave `event_source` contém o termo protegido `source`. O recibo pode indicar a chave rejeitada sem mostrar seu valor. [Teste o pedido individual]({{< relref "/docs/tutorials/manual-run-request" >}}).

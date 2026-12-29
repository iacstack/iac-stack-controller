# CLI de execução do IaCStack

O binário `iacstack` implementa o lado do workflow no contrato de execução. A pipeline de referência usa a CLI nos runners de exemplo. Workflows próprios podem executar o mesmo binário e publicar os mesmos envelopes pelo Argo ou pelo Tekton. A imagem e a CLI de referência são opcionais. [Parâmetros, limites e saídas da CLI de execução](https://iacstack.io/pt-br/docs/reference/execution-cli/). A CLI recebe uma intenção de `iacstack.io/v1alpha1` com `intent.inputs`. Na v0.8.5, preserve os [valores JSON nativos](iacstack-execution-contract.md#inputs-json-da-tentativa) ao consumir `iacstack intent read`. [Contrato de execução](iacstack-execution-contract.md) · [Build dos runners de referência](../Dockerfile)

## Comandos

| Comando | O que faz |
| --- | --- |
| `iacstack intent read` | Valida e imprime o envelope recebido. Capture a saída em uma variável ou arquivo privado. |
| `iacstack intent get sourceRef.repository` | Lê um caminho relativo a `intent`. Strings saem como texto e os demais valores saem em JSON. |
| `iacstack execution binding --reference REV --binding BINDING` | Grava `/tmp/resolved-source` com a revisão e o vínculo resolvidos pelo workflow. |
| `iacstack execution progress --phase Waiting` | Grava `/tmp/execution-state`. Aceita `Running`, `Waiting` e a opção `--drift-detected`. |
| `iacstack approval request --plan-id ID --artifact NAME [--ttl 24h] [--require FIELD] [--review-file FILE]` | Gera `iacstack-approval-request`. Use o UID da execução para vincular a prévia. |
| `iacstack authorization request --token TOKEN` | Grava `authorization-request` para a mutação proposta. |
| `iacstack authorization claim --token TOKEN` | Aguarda a autorização correspondente e confirma o claim no protocolo do perfil. |
| `iacstack execution result --outcome Verified` | Grava `execution-result`. Aceita também `NoChanges`, `Blocked` e `Cancelled`. |

A entrada vem de `INTENT`. Quando definidos, `--intent-file` substitui essa entrada e `WORKFLOW` confirma a identidade de transporte. Passe `--intent-file` e `--output-dir` antes do comando. Os arquivos de saída são gravados em `/tmp` por padrão, com troca atômica e permissão privada. Configure o Argo para publicar os arquivos pelos parâmetros globais correspondentes.

Use `--reason`, `--message` e `--detail CHAVE=VALOR` em `progress` e `result`. A CLI preserva a identidade da intenção, verifica o formato dos diagnósticos e limita os envelopes a 4 KiB. Publique apenas diagnósticos técnicos curtos, sem segredos, state ou conteúdo do plano.

## Aprovação e claim

No gate nativo do Argo, a UI pede `Approve` ou `Reject`, com `Reject` como padrão. A pipeline fornece o token derivado do plano salvo. Ela conclui o step de autorização para o Argo publicar `authorization-request`. Em um step posterior, verifica a integridade, o vínculo de destino e o plano aprovado, e só então tenta o claim.

Em `ControllerClaimV1`, o runner lê a stack e cria uma `IaCStackClaim` com o UID da execução. O controller confirma a concessão no status. Apenas `LegacyPatch` aplica JSON Patch no status. `--timeout` aceita um prazo positivo de até cinco minutos, com 30 segundos por padrão. O workflow só pode iniciar a mutação após um claim confirmado.

| Código | Significado |
| --- | --- |
| `0` | Operação concluída. Para `claim`, a API confirmou a escrita. |
| `2` | Comando, intenção ou envelope inválido. |
| `3` | A intenção vigente rejeitou o claim. |
| `4` | Expirou o prazo para obter o claim. |
| `5` | Falha operacional, inclusive erro de API ou resposta ambígua ao gravar o claim. |

Integrações legadas de reconciliação com autorização desabilitada omitem `authorization request` e `authorization claim`. Solicitações individuais não aceitam esse bypass: exigem `contract.authorization: true`. Todos os demais comandos funcionam localmente. Git, backend, credenciais de infraestrutura, política, aprovação e verificação pertencem ao workflow. [Integrações e autorização](iacstack-execution-contract.md)

## Pedido individual: UID do Workflow

Para executar `IaCStackRunRequest`, use a CLI compatível com o envelope e passe o UID concreto ao Pod que faz o claim.

```yaml
env:
  - name: IACSTACK_WORKFLOW_UID
    value: "{{workflow.uid}}"
```

O claim compara UID, pedido e snapshot base congelados, além de workflow/intenção/token e resourceVersion. UID ausente ou divergente recusa a mutação; um nome reutilizado não substitui o UID. Publique o output global mapeado por `executionBinding` antes de pedir autorização, conclua o step produtor para o Argo expor o output e obtenha o claim em outro step imediatamente antes da ação. Não copie contexto sensível para status/logs.

`kubectl iacstack run`, `request` e `requests` são comandos do operador e usam a identidade Kubernetes atual. Suas permissões/saídas são distintas da CLI no runner. Veja o [contrato dos pedidos](run-request-api.md#cli-submission-and-inspection); Submitted/Pending não significa aceite, grant ou sucesso.

## Nomes dos comandos do executor (v0.8.5)

Os nomes agrupados usam os mesmos handlers, argumentos e arquivos dos comandos anteriores. Use o binário 0.8.5 com a revisão correspondente do kit atualizado; kits fixados em revisões anteriores podem manter `resolve`, `progress` e `result`. Os aliases `execution-binding`, `execution-progress` e `execution-result` também funcionam. O contrato de transporte, approval e authorization não mudam.

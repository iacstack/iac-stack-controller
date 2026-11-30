# CLI de execução do IaCStack

O binário `iacstack` implementa o lado do workflow no contrato de execução. A pipeline de referência usa a CLI nos runners de exemplo. Workflows próprios podem executar o mesmo binário e publicar os mesmos envelopes pelo Argo. A CLI recebe uma intenção de `iacstack.io/v1alpha1` com `intent.inputs`. [Contrato de execução](iacstack-execution-contract.md) · [Build do runner de teste](../tests/e2e/fixtures/runner.Dockerfile)

## Comandos

| Comando | O que faz |
| --- | --- |
| `iacstack intent read` | Valida e imprime o envelope recebido. Capture a saída em uma variável ou arquivo privado. |
| `iacstack intent get sourceRef.repository` | Lê um caminho relativo a `intent`. Strings saem como texto e os demais valores saem em JSON. |
| `iacstack resolve --reference REV --binding BINDING` | Grava `resolved-source` com a revisão e o vínculo resolvidos pelo workflow. |
| `iacstack progress --phase Waiting` | Grava `execution-state`. Aceita `Running`, `Waiting` e a opção `--drift-detected`. |
| `iacstack authorization request --token TOKEN` | Grava `authorization-request` para a mutação proposta. |
| `iacstack authorization claim --token TOKEN` | Aguarda a autorização correspondente e registra o claim no status do CR. |
| `iacstack result --outcome Verified` | Grava `execution-result`. Aceita também `NoChanges`, `Blocked` e `Cancelled`. |

A entrada vem de `INTENT`. Quando definidos, `--intent-file` substitui essa entrada e `WORKFLOW` confirma a identidade de transporte. Passe `--intent-file` e `--output-dir` antes do comando. Os arquivos de saída são gravados em `/tmp` por padrão, com troca atômica e permissão privada. Configure o Argo para publicar os arquivos pelos parâmetros globais correspondentes.

Use `--reason`, `--message` e `--detail CHAVE=VALOR` em `progress` e `result`. A CLI preserva a identidade da intenção, verifica o formato dos diagnósticos e limita os envelopes a 4 KiB. Publique apenas diagnósticos técnicos curtos, sem segredos, state ou conteúdo do plano.

## Aprovação e claim

Na pipeline de referência, a UI do Argo pede apenas `Approve` ou `Reject`, com `Reject` como padrão. A pipeline fornece o token derivado do plano salvo. Ela conclui o step de autorização para o Argo publicar `authorization-request`. Em um step posterior, verifica a integridade, o vínculo de destino e o plano aprovado, e só então tenta o claim.

O comando `claim` usa as credenciais do Pod para ler o CR e aplicar um JSON Patch a `status.claim`, com teste de `resourceVersion`. `--timeout` aceita um prazo positivo de até cinco minutos, com 30 segundos por padrão. O workflow só pode iniciar a mutação após um claim confirmado.

| Código | Significado |
| --- | --- |
| `0` | Operação concluída. Para `claim`, a API confirmou a escrita. |
| `2` | Comando, intenção ou envelope inválido. |
| `3` | A intenção vigente rejeitou o claim. |
| `4` | Expirou o prazo para obter o claim. |
| `5` | Falha operacional, inclusive erro de API ou resposta ambígua ao gravar o claim. |

Workflows com autorização desabilitada omitem `authorization request` e `authorization claim`. Todos os demais comandos funcionam localmente. Git, backend, credenciais de infraestrutura, política, aprovação e verificação pertencem ao workflow. [Integrações e autorização](iacstack-execution-contract.md)

---
title: Referência da CLI de execução
description: Intenção, revisão, autorização e publicação dos resultados no Argo e no Tekton.
weight: 25
---

A CLI `iacstack` é uma implementação de referência para o runner. Você pode criar a própria imagem, instalar plugins e usar outra implementação que respeite o [contrato]({{< relref "/docs/reference/execution-contract" >}}). Quem opera a stack usa [`kubectl iacstack`]({{< relref "/docs/reference/operator-cli" >}}).

Passe os parâmetros globais antes do comando. O diretório de saída deve ser gravável e privado.

```text
iacstack [--intent-file FILE] [--output-dir DIR] COMMAND
```

## 1. Receba a intenção

Declare o argumento `intent` no WorkflowTemplate e encaminhe aos scripts ou containers relevantes por variáveis de ambiente:

```yaml
env:
  - name: INTENT
    value: "{{workflow.parameters.intent}}"
  - name: WORKFLOW
    value: "{{workflow.name}}"
  - name: IACSTACK_WORKFLOW_UID
    value: "{{workflow.uid}}"
```

A v0.9.2 preserva tipos em `intent.inputs`. Leia os [exemplos de arquivos JSON para Terraform, OpenTofu e Ansible]({{< relref "/docs/reference/execution-contract#json-files" >}}).

A CLI valida o envelope, incluindo a identidade do workflow/intenção. `WORKFLOW` confirma a identidade do transporte quando definido. Use `iacstack --intent-file /path/intent.json --output-dir /path/outputs COMMAND` para sobrescrever entrada e diretório de saída; flags globais vêm antes do comando. Por padrão, lê `INTENT` e grava arquivos privados de forma atômica em `/tmp`. O workflow é responsável por validar o alvo e resolver a fonte efetiva, respeitando referência fixada e binding existente.

## 2. Referência de comandos

| Comando | Output / efeito |
| --- | --- |
| `intent read` | Envelope JSON validado em stdout |
| `intent get PATH` | Valor relativo a `intent`; strings em texto, demais valores em JSON |
| `execution binding --reference REV --binding BINDING` | `/tmp/resolved-source` |
| `execution progress --phase Running\|Waiting [--drift-detected]` | `/tmp/execution-state` |
| `approval request --plan-id ID --artifact NAME [--ttl 24h] [--require FIELD] [--review-file FILE]` | `/tmp/iacstack-approval-request` |
| `approval plan-path` | Lê a stack JSON em stdin e identifica o plano |
| `approval decide --plan-id ID --decision Approve\|Reject [--field KEY=VALUE]` | Gera a decisão a partir da stack recebida em stdin |
| `authorization request --token TOKEN` | `/tmp/authorization-request` |
| `authorization claim --token TOKEN [--timeout 30s]` | Solicita o claim e aguarda confirmação |
| `execution result --outcome Verified\|NoChanges\|Blocked\|Cancelled` | `/tmp/execution-result` |
| `report plan [--output FILE]` | Lê o plano JSON em stdin e gera HTML em stdout ou no arquivo escolhido. Proteja os dados do plano. |

Os comandos ilustram o protocolo; posicione-os nos steps adequados da pipeline em vez de reportar sucesso incondicionalmente:

```bash
iacstack intent read > /tmp/intent.json
iacstack intent get sourceRef.repository
iacstack intent get operation
# REV and BINDING are resolved and validated by your workflow.
iacstack execution binding --reference "$REV" --binding "$BINDING"
iacstack execution progress --phase Running
# When observed:
iacstack execution progress --phase Waiting --drift-detected
# After a no-change apply plan:
iacstack execution result --outcome NoChanges
# OR after applying and verifying a change:
# iacstack execution result --outcome Verified
```

Progress e result aceitam `--reason CODE`, `--message TEXT` e `--detail KEY=VALUE` repetível. Mantenha diagnósticos curtos e não sensíveis. Não registre a intenção completa em logs nem copie planos, credenciais ou state para outputs. Envelopes têm limite de 4 KiB.

### Parâmetros de revisão e resultado

- `--plan-id` identifica a mudança revisada com 64 caracteres hexadecimais minúsculos. `--artifact` recebe o nome do artefato. O ID da mudança e o digest da prévia são distintos.
- `--ttl` aceita de 1 segundo a 15 dias. Repita `--require` para até seis campos de decisão únicos. Use nomes DNS válidos e reserve `approval` para o motor.
- `--review-file` vincula os bytes do texto ao `IACSTACK_WORKFLOW_UID`. O arquivo deve ter de 1 byte a 512 KiB. O exemplo Argo aplica um limite adicional de menos de 12.000 caracteres. Restrinja a prévia a dados públicos.
- `execution progress` e `execution result` aceitam `--reason CODE`, `--message TEXT` e `--detail KEY=VALUE` repetível com chaves únicas.
- `execution result` aceita `--collect-outputs` (JSON do Terraform ou OpenTofu em stdin) ou `--output-values-file FILE` (seleção pública em JSON). A publicação requer outputs declarados e apply da base com `Verified` ou `NoChanges`. `--outputs-sha256 HEX` registra evidência de um apply `Verified` com UID.
- `--outputs-sha256 HEX` registra evidência de saídas de um `apply` com `Verified`. Exige SHA-256 válido e `IACSTACK_WORKFLOW_UID`. Para publicar os valores em si, use as opções de coleta.
- `--collect-execution-data` coleta as variáveis públicas declaradas. Combine com `--execution-data-json` para interpretar todas como JSON. Falha de coleta pode produzir `Unavailable`. Confira o recibo separadamente.

No script de revisão do Argo, `TOKEN` e `WORK_DIR` vêm do workflow. A CLI grava o envelope. A tarefa publica o arquivo pelo mapeamento de aprovação.

```bash
iacstack approval request --plan-id "$TOKEN" --artifact plan-review-text \
  --ttl 1h --review-file "$WORK_DIR/review.txt"
```

Para revisar e decidir, use `kubectl iacstack plan` e `approve` ou `reject`. O utilitário `approval decide` sozinho não verifica os bytes da prévia exigida para aprovar. O nome de arquivo `iacstack-approval-request` é mapeado pelo exemplo Argo para o parâmetro global `approval-request`.

## 3. Publique outputs no Argo

Para publicar os arquivos do Pod, declare os parâmetros globais em `outputs` no mesmo nível de `container`. Cada etapa expõe apenas as saídas que produz.

```yaml
outputs:
  parameters:
    - name: execution-binding
      globalName: execution-binding
      valueFrom:
        path: /tmp/resolved-source
        default: ""
    - name: execution-result
      globalName: execution-result
      valueFrom:
        path: /tmp/execution-result
        default: ""
```

Configure os mesmos nomes no alias dos values Helm. Para progresso e autorização, mapeie `/tmp/execution-state` e `/tmp/authorization-request` da mesma forma nos steps produtores. Sinais opcionais não devem virar inputs obrigatórios em integrações que os omitem. Os outputs são observados quando o Argo os publica; gravar um arquivo não notifica imediatamente o controller.

Use `executionBinding`, `executionProgress`, `authorizationRequest` e `executionResult` no registro. Os nomes Argo são configuráveis; os arquivos escritos pela CLI v0.9.2 têm seus nomes próprios. O mapeamento abaixo conecta essas duas partes sem alterar os envelopes ou o status.

## 4. Workflow com autorização habilitada

A aprovação humana ou por política decide se uma mudança é aceitável. A autorização do controller verifica a identidade e a intenção vigentes. São controles distintos.

Nos Quickstarts com Argo, use o trecho abaixo dentro do alias em `workflows`. `controllerClaim` seleciona `ControllerClaimV1` e `reviewDigest` vincula a aprovação aos bytes da prévia.

```yaml
contract:
  authorization: true
  controllerClaim: true
  reviewDigest: true
parameters:
  input:
    intent: intent
  output:
    executionBinding: execution-binding
    executionProgress: execution-progress
    authorizationRequest: authorization-request
    executionResult: execution-result
    approvalRequest: approval-request
```

Depois de resolução, plan e política/aprovação, derive um token do plano revisado e contexto exatos (incluindo binding do backend). Execute em um step dedicado ao pedido:

```bash
iacstack authorization request --token "$TOKEN"
```

Publique a saída:

```yaml
outputs:
  parameters:
    - name: authorization-request
      globalName: authorization-request
      valueFrom:
        path: /tmp/authorization-request
```

Conclua o step para que o Argo exponha o pedido. Em outro step, recupere e confira o mesmo plano salvo, revisão efetiva, binding do alvo e token. Só então execute:

```bash
set -euo pipefail
iacstack authorization claim --token "$TOKEN" --timeout 30s
# Only after successful claim, execute the verified saved plan.
# Verify the actual outcome before publishing Verified.
```

Com `ControllerClaimV1`, conceda ao runner confiável `get` na IaCStack de destino e `create` em `iacstackclaims` no namespace da stack. O controller grava o claim em status. O runner espera a confirmação do UID e da concessão antes de modificar o alvo. O modo anterior `LegacyPatch` requer `patch` de status estritamente restrito à identidade e ao claim permitidos, com controle de admissão. Mantenha as permissões do motor, da infraestrutura e do backend separadas. Não dê escrita em status a clientes operacionais.

O timeout do claim aceita um valor positivo até cinco minutos. O padrão é 30 segundos.

| Código | Significado |
| --- | --- |
| 0 | Sucesso; escrita do claim confirmada pela API |
| 2 | Comando, intenção ou envelope inválido |
| 3 | Claim rejeitado pela intenção vigente |
| 4 | Timeout do claim |
| 5 | Falha operacional ou escrita ambígua |

Nunca faça apply se o claim retornar código diferente de zero. Claim não é aprovação humana nem lock de infraestrutura. Para `contract.authorization: false`, omita os dois comandos de autorização e o mapeamento de seu output; o controller não identifica atomicamente o início do apply e aguarda o término da tentativa ativa.

### Como o Tekton entrega os mesmos dados

Os [exemplos Tekton]({{< relref "/docs/reference/tekton-roles" >}}) usam `pipelineRef` com o digest da Pipeline admitida. A Task de plano recebe `intent`, `workflow` e `uid` como parâmetros. Os [scripts do runner](https://github.com/iacstack/iac-stack-controller/tree/89e074cbd56dc54305954f6fcf54a60e645a43a9/scripts/runner/tekton) fazem a entrega.

1. `plan.sh` grava `decision` e `plan-id`. Em caso de mudança, gera a revisão e o pedido de aprovação.
2. `publish.sh` cria o Secret imutável da revisão quando necessário. `signal.sh` publica o resultado `signal` com a identidade, a resolução, a decisão e as referências da revisão, se houver.
3. A CustomRun aguarda a decisão quando há aprovação. A etapa de alteração confere os dados, solicita o claim e só então altera o alvo. O script copia `execution-result` para o caminho do resultado `result`. O workspace guarda os arquivos internos da tentativa.

## 5. Escolha o resultado terminal

| Outcome | Quando usar |
| --- | --- |
| NoChanges | Plan de apply confirma ausência de mudança; não exige mutação |
| Verified | Mudança aplicada e verificada, ou destroy verificado; claim obrigatório com autorização habilitada |
| Blocked | Recusa funcional, inclusive alvo inválido ou rejeição de política antes da mutação |
| Cancelled | Cancelamento deliberado sem iniciar mutação |

Para `NoChanges` e `Verified`, o motor precisa confirmar o sucesso da execução. Falha nativa sem resultado funcional é falha operacional; sucesso nativo sem resultado válido bloqueia reconciliação. Publique a resolução da fonte antes de progresso, autorização ou sucesso. Blocked pode ser publicado antes da resolução em caso de recusa de input. Para destroy, use Verified após verificar ausência, não NoChanges.

O workflow é responsável por Git, identidade e locking do backend, política, credenciais, integridade do plano, apply e verificação. O controller é responsável por agendamento, exclusividade de tentativa, reconciliação e estado do contrato.

[Especificação completa do transporte](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/docs/iacstack-execution-contract.md) · [Guia de implementação da CLI](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/docs/iacstack-execution-cli.md) · [Crie um workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Adote uma pipeline existente]({{< relref "/docs/tutorials/bring-your-own" >}})

## UID de pedido individual

Para `IaCStackRunRequest`, use a CLI da mesma versão do controller e defina no Pod de mutação, junto de INTENT e WORKFLOW:

```yaml
env:
  - name: IACSTACK_WORKFLOW_UID
    value: "{{workflow.uid}}"
```

O claim confere o UID concreto do Workflow e a identidade congelada do pedido/base. UID ausente ou errado falha de forma segura; nunca altere se o claim retornar erro. Pedidos individuais exigem `contract.authorization: true`, em Continuous e OnDemand; a opção legada sem handshake acima não se aplica. Retry usa os inputs salvos; outro pedido não substitui a ação revisada. Os [comandos de pedido do operador]({{< relref "/docs/reference/run-requests#envie-e-acompanhe-uma-identidade" >}}) usam a identidade Kubernetes atual e não concedem aprovação ou acesso ao alvo.

## CLI do operador versus CLI do runner

Instale o [plugin de operação]({{< relref "/docs/getting-started/install-cli" >}}) na sua máquina. Consulte `status` para a tentativa atual, `steps` para localizar a tarefa e `logs --step` para ver os logs. Para uma execução retida, use `--sequence`. Revise com `plan` e vincule `approve` ou `reject` ao `--plan-id`. Consulte [permissões e armazenamento da revisão]({{< relref "/docs/reference/operator-cli" >}}).

## Nomes dos comandos do executor (v0.9.2)

Os nomes agrupados usam os mesmos handlers, argumentos e arquivos dos comandos anteriores. Use o binário 0.9.2 com a revisão correspondente do kit atualizado; kits fixados em revisões anteriores podem manter `resolve`, `progress` e `result`. Os aliases `execution-binding`, `execution-progress` e `execution-result` também funcionam. O contrato de transporte, approval e authorization não mudam.

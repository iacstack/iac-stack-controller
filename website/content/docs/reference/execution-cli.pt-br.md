---
title: Referência da CLI de execução
description: Comandos, transporte de outputs no Argo, semântica de resultados e autorização.
weight: 25
---

**Motores de workflow.** Os exemplos de transporte abaixo usam Argo. Na v0.8.5, Tekton Pipelines é suportado e exige configuração explícita. O controller observa resultados intermediários das TaskRuns antes de autorizar Apply. Uma CustomRun aguarda a decisão de aprovação existente. Quando exigido, confira o digest do preview sanitizado e valide o plano salvo privado separadamente. O runner deve obter o claim técnico exigido antes da mutação. [Arquitetura]({{< relref "/docs/architecture" >}}) · [API do operador]({{< relref "/docs/reference/iacstack-api" >}})

A CLI `iacstack` roda dentro dos Pods de workflow. É o cliente de referência do contrato de execução, não substitui kubectl, Terraform, OpenTofu nem sua pipeline. Use o binário incluído no runner da release ou copie para [sua própria imagem]({{< relref "/docs/tutorials/custom-runner" >}}).

## 1. Receba a intenção

Declare o argumento `intent` no WorkflowTemplate e encaminhe aos scripts ou containers relevantes por variáveis de ambiente:

```yaml
env:
  - name: INTENT
    value: "{{workflow.parameters.intent}}"
  - name: WORKFLOW
    value: "{{workflow.name}}"
```

A v0.8.5 preserva tipos em `intent.inputs`. Leia os [exemplos de arquivos JSON para Terraform, OpenTofu e Ansible]({{< relref "/docs/reference/execution-contract#json-files" >}}).

A CLI valida o envelope, incluindo a identidade do workflow/intenção. `WORKFLOW` confirma a identidade do transporte quando definido. Use `iacstack --intent-file /path/intent.json --output-dir /path/outputs COMMAND` para sobrescrever entrada e diretório de saída; flags globais vêm antes do comando. Por padrão, lê `INTENT` e grava arquivos privados de forma atômica em `/tmp`. O workflow é responsável por validar o alvo e resolver a fonte efetiva, respeitando referência fixada e binding existente.

## 2. Referência de comandos

| Comando | Output / efeito |
| --- | --- |
| `intent read` | Envelope JSON validado em stdout |
| `intent get PATH` | Valor relativo a `intent`; strings em texto, demais valores em JSON |
| `execution binding --reference REV --binding BINDING` | `/tmp/resolved-source` |
| `execution progress --phase Running\|Waiting [--drift-detected]` | `/tmp/execution-state` |
| `authorization request --token TOKEN` | `authorization-request` |
| `authorization claim --token TOKEN [--timeout 30s]` | Claim atômico no status da IaCStack pela API Kubernetes |
| `execution result --outcome Verified\|NoChanges\|Blocked\|Cancelled` | `execution-result` |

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

## 3. Publique outputs no Argo

Criar um arquivo no Pod não basta: o template deve expô-lo com parâmetro global correspondente. O workflow direto declara os outputs abaixo no nível do template (irmão de script):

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

Use `executionBinding`, `executionProgress`, `authorizationRequest` e `executionResult` no registro. Os nomes Argo são configuráveis; os arquivos escritos pela CLI v0.8.5 têm seus nomes próprios. O mapeamento abaixo conecta essas duas partes sem alterar os envelopes ou o status.

## 4. Workflow com autorização habilitada

A aprovação humana ou por política decide se uma mudança é aceitável. A autorização do controller verifica a identidade e a intenção vigentes. São controles distintos.

O alias deve usar este mapeamento:

```yaml
contract:
  authorization: true
parameters:
  input:
    intent: intent
  output:
    executionBinding: execution-binding
    executionProgress: execution-progress
    authorizationRequest: authorization-request
    executionResult: execution-result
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

O claim usa credenciais da API Kubernetes e teste atômico de resourceVersion. O timeout padrão é 30s, positivo e limitado a cinco minutos. Códigos de saída:

| Código | Significado |
| --- | --- |
| 0 | Sucesso; escrita do claim confirmada pela API |
| 2 | Comando, intenção ou envelope inválido |
| 3 | Claim rejeitado pela intenção vigente |
| 4 | Timeout do claim |
| 5 | Falha operacional ou escrita ambígua |

Nunca faça apply se o claim retornar código diferente de zero. Claim não é aprovação humana nem lock de infraestrutura. Para `contract.authorization: false`, omita os dois comandos de autorização e o mapeamento de seu output; o controller não identifica atomicamente o início do apply e aguarda o término da tentativa ativa.

## 5. Escolha o resultado terminal

| Outcome | Quando usar |
| --- | --- |
| NoChanges | Plan de apply confirma ausência de mudança; não exige mutação |
| Verified | Mudança aplicada e verificada, ou destroy verificado; claim obrigatório com autorização habilitada |
| Blocked | Recusa funcional, inclusive alvo inválido ou rejeição de política antes da mutação |
| Cancelled | Cancelamento deliberado sem iniciar mutação |

NoChanges e Verified exigem Argo Succeeded nativo. Falha nativa sem resultado funcional é falha operacional; sucesso nativo sem resultado válido bloqueia reconciliação. Publique a resolução da fonte antes de progresso, autorização ou sucesso. Blocked pode ser publicado antes da resolução em caso de recusa de input. Para destroy, use Verified após verificar ausência, não NoChanges.

O workflow é responsável por Git, identidade e locking do backend, política, credenciais, integridade do plano, apply e verificação. O controller é responsável por agendamento, exclusividade de tentativa, reconciliação e estado do contrato.

[Especificação completa do transporte](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-contract.md) · [Guia de implementação da CLI](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-cli.md) · [Crie um workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Adote uma pipeline existente]({{< relref "/docs/tutorials/bring-your-own" >}})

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

## Nomes dos comandos do executor (v0.8.5)

Os nomes agrupados usam os mesmos handlers, argumentos e arquivos dos comandos anteriores. Use o binário 0.8.5 com a revisão correspondente do kit atualizado; kits fixados em revisões anteriores podem manter `resolve`, `progress` e `result`. Os aliases `execution-binding`, `execution-progress` e `execution-result` também funcionam. O contrato de transporte, approval e authorization não mudam.

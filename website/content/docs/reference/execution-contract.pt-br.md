---
title: Contrato de execução e CLI
weight: 20
---

Configure no controller um alias de workflow, o modo de namespace, o nome do template, a ServiceAccount e o mapeamento dos parâmetros. O controller envia a intenção como JSON. O workflow resolve a fonte efetiva e o alvo antes de publicar os resultados.

| Sinal | Significado |
| --- | --- |
| `intent` | Entrada enviada pelo controller com a operação, a fonte, os inputs e a identidade da tentativa. |
| `resolved-source` | Revisão efetiva e vínculo com o alvo identificados pelo workflow. |
| `execution-state` | Progresso, espera e observação de drift quando disponíveis. |
| `authorization-request` | Token associado à mudança revisada quando a integração usa autorização. |
| `execution-result` | Resultado funcional, como `NoChanges`, `Verified`, `Blocked` ou `Cancelled`. |

## Chaves de mapeamento do alias

| Chave de saída do alias (v0.3.0+) | Chave anterior (ainda aceita) | `globalName` de referência no Argo |
| --- | --- | --- |
| `executionBinding` | `resolvedSource` | `resolved-source` |
| `executionProgress` | `state` | `execution-state` |
| `authorizationRequest` | `authorization` | `authorization-request` |
| `executionResult` | `result` | `execution-result` |

As chaves acima são do registro (`workflows[].parameters.output`), não do WorkflowTemplate. Use qualquer nome de parâmetro Argo que corresponda ao `globalName` publicado. Se informar as duas chaves de um par, elas devem apontar para o mesmo nome; a configuração rejeita nomes conflitantes. Os nomes de referência, os envelopes JSON e os valores de resultado não mudaram. `parameters.input.intent` e `parameters.output.approvalRequest` também não mudaram.

## Aprovação e autorização

A aprovação humana ou por política decide se a mudança é aceitável. O controller confirma que a tentativa ainda corresponde à intenção vigente. O workflow solicita a autorização, aguarda o token correspondente e registra o claim imediatamente antes do apply. O token deve identificar a alteração exata revisada. O workflow confere a integridade do plano e o vínculo com o backend.

Um alias de confiança pode usar `contract.authorization: false`. Nesse modo, o workflow omite o pedido de autorização e o claim, e o controller acompanha a tentativa ativa até seu término. Limite o apply direto a alvos compatíveis com esse modelo.

## Use a CLI ou traga seu runner

A CLI de execução implementa o protocolo do lado do workflow. Um runner próprio pode incluir o binário versionado `iacstack` para ler a intenção, reportar fonte e progresso, solicitar e confirmar autorização e publicar o resultado. O workflow também pode implementar diretamente o transporte. Mantenha planos completos, state e segredos fora do status e dos parâmetros do workflow.

[Traga seu workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Design da CLI e do transporte](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/execution-cli.md)

Para a sintaxe completa dos comandos, mapeamento de outputs, semântica dos resultados e códigos de falha do claim, use a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}). Consulte a [especificação completa do transporte](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-contract.md) para regras de identidade, envelopes e lifecycle.

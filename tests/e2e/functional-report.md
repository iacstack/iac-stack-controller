# Diagnóstico funcional offline

Este relatório complementar organiza observações já sanitizadas dos cenários `deletion`, `suspended-deletion` e `exclusive`. Não chama o executor, não consulta o cluster e não emite recibo de qualificação. O resultado do cenário e o estado funcional terminal são independentes. Uma falha do cenário pode deixar o estado terminal desconhecido. Uma espera observada não demonstra o desfecho.

O [contrato de execução](../../docs/iacstack-execution-contract.md) distingue a fase do motor do resultado funcional. Na exclusão com destruição, espera-se um desfecho verificável e o estado Destroyed após Verified. Durante a espera, o alvo deve continuar preservado. Em [Continuous](../../docs/run-request-api.md), o resultado do pedido individual deve ser observável e os inputs da base devem permanecer preservados.

## Validação independente da apresentação

Use `python3 -I -B tests/e2e/functional_report.py --markers < sintetico.txt` com o [fluxo sintético do coletor](functional-capture.md). A saída tabulada mostra os resultados na ordem produzida pelo coletor. O sinal `-` representa dados desconhecidos. Sem essa opção, a entrada JSON original permanece disponível.

O job de PR `report-validation` usa exclusivamente `python3 -I -B tests/e2e/test_report_pipeline.py`. Compara a saída integral de uma fixture sintética fixa, inclusive os marcadores FAIL e BLOCKED. Uma divergência ou erro encerra o job com código diferente de zero. O sucesso confirma a fidelidade do relatório. Não substitui a validação funcional, não decide o gate e não altera os demais jobs.

## Entrada local

Um documento JSON por versão e revisão. Cada item é uma observação independente. O operador seleciona os marcadores de uma única tentativa por item a partir de registros já consolidados. Não fornecer logs, comandos, erros livres, dados de objetos ou valores de inputs. Os horários são UTC. Exemplo sintético de formatação com números e revisão ilustrativos

```json
{
  "version": "0.8.0",
  "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "observations": [
    {
      "source": "ci",
      "run": 10,
      "job": 20,
      "start": "2026-01-01T00:00:00Z START case=deletion engine=tekton binary=tofu child=none check=scenario",
      "end": "2026-01-01T00:00:12Z FAIL case=deletion engine=tekton binary=tofu child=none check=scenario"
    },
    {
      "source": "fixture",
      "case": "exclusive",
      "observation": "scheduled_inputs_preserved"
    }
  ]
}
```

Para renderizar dados locais e testar apenas a apresentação, a partir da raiz do repositório

```sh
python3 -I -B tests/e2e/functional_report.py < observations.json
python3 -I -B tests/e2e/test_functional_report.py
```

| Origem | Leitura |
|---|---|
| `ci` | IDs numéricos `run` e `job`, com `number` e `attempt` opcionais. Use START e o marcador final PASS ou FAIL já existentes. Só START produz incomplete. Só o marcador final preserva o resultado sem duração. Uma linha é localização do marcador, sem inferência sobre a primeira etapa divergente. |
| `local_kind` | Observação real isolada. Informe `case`, `engine` (argo ou tekton), `binary` (terraform ou tofu), `result` (PASS, FAIL ou incomplete) e, se conhecidos, `line` e o par `started_at` e `finished_at`. |
| `fixture` | O exemplo em memória documenta apenas agendamento e preservação de inputs. Sempre parcial, sem motor executado nem resultado terminal. |

## Interpretação

- `duration_seconds` usa apenas início e fim do cenário. `checkpoint_at` no CI registra separadamente o intervalo até o marcador final em `checkpoint_gap_seconds`. Valores em segundos arredondados para milissegundos.
- `timeout_limit_seconds` indica o limite conhecido. Registre `timeout` como `suspected`, `confirmed` ou `not_observed` apenas com evidência correspondente. Nenhum intervalo confirma timeout automaticamente.
- Registre `first_divergence` somente quando demonstrada (preparation, observation, cli, wait ou completion). `last_observed` descreve a última observação não terminal. Use `terminal` para um desfecho documentado e `target` para o efeito observado (preserved ou removed). Consulte [os campos aceitos](functional_report.py).
- Ausências aparecem como `null` ou metadados omitidos. Nenhum resultado local preenche lacunas de CI. `change_scope=report_only` identifica esta mudança de apresentação. O relatório não determina causa raiz nem altera a matriz original.

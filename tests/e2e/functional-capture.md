# Captura local de marcadores de teste

O coletor lê a entrada padrão e produz um documento JSON `functional-capture/v1` ao fim do fluxo. O escopo `report_only` mantém o diagnóstico separado de resultados de qualificação. Não inicia testes, consulta ambientes ou publica artefatos. O [diagnóstico](functional-report.md) também usa este coletor no modo `--markers`.

## Exemplo sintético

Salve o trecho como `sintetico.txt`. Use apenas um fluxo já sanitizado de uma tentativa por arquivo. Não envie logs brutos.

```text
{"version":"0.8.0","source":"fixture","origin":"synthetic","expected":{"format-sample":"PASS"}}
2026-01-01T00:00:01Z START case=format-sample engine=none binary=none child=none check=scenario
2026-01-01T00:00:01.125Z PASS case=format-sample engine=none binary=none child=none check=completed terminal=Completed timeout=not_observed
```

```sh
python3 -I -B tests/e2e/functional_capture.py < sintetico.txt
python3 -I -B tests/e2e/test_functional_capture.py
```

O exemplo produz uma observação de fixture com duração de 0,125 s. PASS reproduz o marcador de teste. Não concede aprovação ao produto.

## Limites de interpretação

- No cabeçalho, declare versão, fonte (`fixture` ou `execution`), origem (`synthetic` ou `recorded`) e o mapa `expected` de nomes públicos de cenários para resultados esperados (PASS, FAIL, BLOCKED, SKIP ou TIMEOUT). Esses campos descrevem a entrada e não atestam procedência. Use apenas identificadores estáveis sem dados de usuário.
- START abre a medição por cenário, motor e ferramenta. ASSERT não encerra o cenário. Resultados finais fecham a medição. Um segundo START simultâneo para a mesma chave é ambíguo. Use fluxos separados para execuções simultâneas com a mesma chave.
- A duração em segundos usa apenas o par de horários UTC correspondente, com precisão de milissegundos. Um resultado sem início ou sem horários fica sem duração. Um início aberto no fim do fluxo gera `incomplete`. Cenários sem marcador não geram resultados.
- No marcador final, os campos opcionais em ordem são `divergence`, `terminal` e `timeout`. Informe somente fatos observados. Um código de linha indica localização. A primeira divergência depende de declaração explícita. O estado terminal do objeto observado independe do resultado do teste.
- TIMEOUT indica expiração explícita. Os demais eventos só registram timeout se declarado como `suspected`, `confirmed` ou `not_observed`. A duração sozinha não confirma expiração. Dados ausentes ficam nulos.
- O coletor não copia texto livre ou o conteúdo geral de `check`. Linhas em branco são ignoradas. Entrada inválida encerra com código 2, mensagem genérica e sem saída parcial.

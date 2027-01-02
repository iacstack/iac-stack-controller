---
title: Siga uma mudança de rede até os consumidores
linkTitle: Impacto das saídas
description: Associe uma seleção de saídas a um Check somente leitura e encontre a evidência da tentativa atual.
archiveVersion: v0.9.0
weight: 3
---

**Composition e impacto são independentes.** Uma Composition agrupa Stacks em um pedido. O Output Contracts V2 mostra se uma saída alterada afeta uma consumidora. Para explorar o primeiro caso, [crie duas Stacks no Kind]({{< relref "/docs/getting-started/composition-kind" >}}).

[Confirme a descoberta de V2]({{< relref "/docs/platform-090" >}}). O exemplo usa stacks diretas em `payments` e independe de Composition. É preciso consultar a produtora e listar as stacks desse namespace. Uma listagem pode expor dados de outras equipes. Se o acesso for restrito, solicite uma consulta autorizada ao operador.

## Escolha o que observar

Suponha que `network` publique `spec.outputs: [database_subnets, compute_subnets]`. Selecione apenas valores autorizados e não sensíveis. Em `db`, inclua este **trecho de spec** na declaração revisada. A consumidora `compute` assina `compute_subnets`. A stack `app` depende apenas de `db`. A declaração sozinha não cria uma rede nem registra um checker.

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

`inputRefs` fornece um valor tipado. `checkOutputKeys` seleciona o impacto em uma dependência. Exige `checkOnOutputChange: true` e todas as chaves consumidas dessa produtora, inclusive usos indiretos. Use de 1 a 32 chaves distintas por filtro e até 32 somadas nas arestas filtradas de uma stack. Mantenha a inscrição ampla sem a lista se a cobertura for incerta. Alterar só o filtro não solicita Apply.

O primeiro mapa público completo após um Apply Continuous verificado estabelece a referência. Uma mudança comparável em `database_subnets` pode pedir um Check somente leitura em `db`. A aresta de `compute` fica fora da mudança. O impacto em `app` continua possível. Somente uma nova publicação elegível de `db` pode acionar seus próprios assinantes.

## Leia o resultado

```sh
kubectl iacstack impact network --outputs -n payments -o json
kubectl -n payments get iacstack db -o jsonpath='{.status.dependencyImpactV2}'
```

Confira os UIDs de origem e destino, a sequência da produtora e a geração do destino. Leia separadamente `depth`, `assessment`, `reason` e `checkState`. Compare as [projeções de exemplo](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/impact.json). A CLI pode encerrar com sucesso e `partial=true`. Evidência ausente permanece desconhecida.

| Observação | Próxima ação |
|---|---|
| `Affected` ou `TypeChanged` | Confira o `checkRef` da consumidora direta e o UID exato do pedido. `Requested` confirma a entrega. Consulte o resultado do Check separadamente. |
| `Unchanged` | As chaves comparáveis não mudaram. O digest amplo pode ter mudado por outra chave. |
| `Possible` | Confira a próxima aresta. Uma relação transitiva não provoca Check automático. |
| `Unknown`, evidência desatualizada ou perfil incompatível | Confira `status.outputContractV2` da produtora, seleção e perfil do checker. Aguarde evidência íntegra. V1 só pode agir com evento próprio válido. |

O mapa público completo admite 2.048 bytes. Com 2.049 bytes a publicação observada ficou indisponível. Os valores anteriores marcados como desatualizados não serviam como entrada atual. Após a recuperação, verifique lacunas de cobertura antes de concluir. O envelope de execução tem limite próprio de 4.096 bytes. Quando aplicável, o sinal de plano do Tekton admite 2.700 bytes. Nunca trunque dados para caber.

Um Check pode informar `ChangesDetected`. Ele não obtém claim de Apply, não muda o state e não concede aprovação. Investigue a divergência e use o fluxo normal de revisão para corrigir.

## O que permanece após a limpeza

```sh
kubectl iacstack status db -n payments -o json
kubectl iacstack history db -n payments -o json
```

Comece pela execução atual e seu encerramento. A consulta nativa depende de Workflow ou PipelineRun retido, associado ao UID da stack, acesso ao namespace de execução e integração compatível. Se a sequência 2 estiver na lista, consulte essa tentativa.

```sh
kubectl iacstack status db -n payments --sequence 2 -o json
```

Após a coleta do nativo, a evidência ausente continua indisponível. Uma leitura negada também deixa o resultado desconhecido para aquele leitor. Consulte o pedido retido e as observações externas autorizadas. Logs, painéis e artefatos têm retenção própria e podem estar incompletos. Nem CLI nem portal mantêm um arquivo histórico do Controller. Nunca aprove, tente novamente ou infira sucesso com base em um gráfico, execução ausente ou plano antigo. Veja as [permissões de operação]({{< relref "/docs/reference/operator-cli" >}}#history).

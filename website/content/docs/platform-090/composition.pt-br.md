---
title: Peça um banco ou um ambiente web
linkTitle: Composição
archiveVersion: v0.9.0
weight: 2
description: Confira um pedido de catálogo e acompanhe as filhas sem duplicar a entrega.
---

**Começando do zero?** Siga o [Quickstart de Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}}) com a v0.9.2. Este guia da v0.9.0 parte de um catálogo já configurado.

[Confira as capacidades]({{< relref "/docs/platform-090" >}}). Peça à plataforma uma oferta de teste, um único canal de entrega e acesso ao destino escolhido. Use um diretório privado vazio, Python 3 e o mesmo terminal da consulta inicial. Execute um comando por vez. Pare no primeiro erro.

## 1. Confira o pedido de banco

O [índice de exemplo](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/catalog.json) descreve `relational-database` na versão `1.0.0`, com uma filha de ID lógico `database`. A oferta exige `size` e `dataClassification`. O texto `sensitive` é uma classificação. Mantenha segredos fora de parâmetros, saídas e recibos. A fonte é fictícia. Use um laboratório com o catálogo correspondente ou substitua os dados pelos da sua oferta revisada em todas as etapas.

```sh
kubectl iacstack catalog list --catalog payments-public -n payments
kubectl iacstack catalog describe relational-database --version 1.0.0 --catalog payments-public -n payments
printf '%s\n' '{"size":"medium","dataClassification":"sensitive"}' > params.json
kubectl iacstack composition generate payments-db --template relational-database --version 1.0.0 --catalog payments-public --parameters-file params.json -n payments -o yaml > request.yaml
kubectl iacstack composition validate -f request.yaml --catalog payments-public -n payments
kubectl iacstack composition preview -f request.yaml --catalog payments-public -n payments -o json
kubectl create --dry-run=server --validate=strict -n payments -f request.yaml
```

Confira versão, digest e destino em `request.yaml`. A prévia mostra `validationScope=PublicSchema`, `specDigest`, revisão e IDs lógicos. Com o [pedido exato de exemplo](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/request.json), o digest da spec começa com `sha256:d74e57ea`. Compare **todos** os dígitos com a [prévia esperada](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/preview.json). O dry-run testa a admissão sem persistir. Nenhuma dessas etapas cria o plano de execução.

## 2. Entregue uma vez

**Destino GitOps.** Envie o YAML revisado pelo repositório designado. Somente o sincronizador escreve. Confira a revisão autenticada e o objeto admitido. Guarde o recibo verificado ou use o UID registrado do pai. Pule o comando direto.

**Somente para destino direto.** O comando seguinte pode iniciar trabalho real e gerar custos. Execute uma única vez em destino de teste expressamente autorizado, com o catálogo previsto e nome livre. A visibilidade da oferta não concede permissão de envio ou aprovação.

```sh
kubectl create --validate=strict -n payments -f request.yaml -o json > receipt.json
```

Em caso de sucesso, confira no registro de entrega o contexto do cluster, namespace, nome, spec admitida, geração e UID do recibo. O objeto Kubernetes sozinho não identifica quem enviou o pedido. Com o recibo completo e verificado, prossiga. Pare se o UID estiver vazio ou divergir.

```sh
PARENT_UID=$(python3 -c 'import json; print(json.load(open("receipt.json"))["metadata"]["uid"])')
kubectl iacstack composition describe payments-db --uid "$PARENT_UID" -n payments -o json
```

**Resposta perdida ou 409.** Não repita o CREATE. Desconsidere recibos incompletos. Consulte apenas o destino original.

```sh
kubectl -n payments get iacstackcomposition payments-db -o json
```

Exija prova autenticada que vincule a entrega àquele UID e à spec. Só o nome não basta. Se o objeto sumiu, foi substituído ou não se pode provar a origem, mantenha o pedido pendente com o operador. Nunca troque para GitOps, stacks diretas ou outro endpoint para recuperar uma escrita.

## 3. Descubra quem deve agir

Leia `phase`, `reason` e `nextAction.actor/code/childID` em conjunto. Compare `items[]` da CLI com `status.children[]` do pai.

| Observação | Próxima ação |
|---|---|
| `Reserved`, `Progressing` ou `Partial` | Aguarde o Controller criar e reler o conjunto suspenso. Confira quota, política e linhas ausentes ou desatualizadas. Não edite a filha. |
| `WaitingForRequest` | O operador confere a filha OnDemand e envia um [RunRequest]({{< relref "/docs/reference/run-requests" >}}) autorizado quando necessário. |
| `WaitingForApproval` | O revisor confere o UID da filha e lê o [plano vigente]({{< relref "/docs/operations/approval" >}}). Um plano alterado exige nova decisão. |
| 403 ou `Blocked` | Pare. Peça ao operador que confira identidade, namespace, grant, dependência e admissão. Uma rejeição não autoriza nova tentativa. |
| `Unknown`, detalhe indisponível ou efeito incerto | Preserve o recibo e confira a execução nativa e o destino com o responsável. Resolva a incerteza antes de iniciar outra operação. |

Para aceitar `Ready`, exija condição verdadeira atual, geração do pai igual à observada, commit e digest esperados e todas as filhas obrigatórias. Em cada GET autorizado, confira UID da filha, anotação do UID do pai, ID lógico, geração e geração observada. Releia o pai. Uma visão parcial ou geração diferente não comprova convergência.

## Um ambiente web segue o mesmo fluxo

A plataforma pode oferecer `web-vpc` → `web-ec2` → `web-nginx` em um pacote. Confira na prévia os três IDs e as duas dependências. A filha de computação recebe `vpc_id`, `subnet_id` e uma **lista** em `security_group_ids`. O NGINX recebe `instance_id` e um **objeto** em `host_vars`. Aguarde valores públicos atuais de cada produtora. Nunca invente valores para contornar uma publicação ausente. O teste em Kind usou fontes controladas e verificação HTTP. O [exemplo 0.8.5](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/website/content/docs/labs/web-server.pt-br.md) explica as stacks individuais e gera custos se executado na AWS.

No catálogo isolado da [fixture web](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/e2e/variants/client.py), a oferta `bundle` aceita `message`. Use os nomes do laboratório somente quando o operador confirmar os três IDs web e a revisão. A prévia deve mostrar as duas dependências. Interrompa se aparecer o pacote genérico de seis filhas. Para GitOps, revise o arquivo no repositório e confira o commit entregue pelo sincronizador. Para um destino direto distinto, siga a etapa 2 com o arquivo e nome deste exemplo. Compare as specs, preservando os UIDs próprios de cada destino.

```sh
printf '%s\n' '{"message":"served-by-kind"}' > web-params.json
kubectl iacstack catalog describe bundle --version 1.0.0 --catalog lab-public -n payments
kubectl iacstack composition generate web-demo --template bundle --version 1.0.0 --catalog lab-public --parameters-file web-params.json -n payments -o yaml > web.yaml
kubectl iacstack composition preview -f web.yaml --catalog lab-public -n payments -o json
```

Excluir o pai retém as filhas suspensas e pode manter recursos faturáveis. Confira as [regras do ciclo de vida]({{< relref "/docs/platform-090/installation" >}}) antes da limpeza.

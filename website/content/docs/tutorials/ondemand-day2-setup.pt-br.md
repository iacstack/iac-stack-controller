---
title: Prepare o exemplo local OnDemand
linkTitle: Setup opcional Day 2
description: Runner personalizado, namespaces dedicados e permissões por alvo nomeado.
weight: 65
---

O [guia de Day 2]({{< relref "/docs/tutorials/ondemand-day2" >}}) começa pelo workflow. Este setup assume Argo e Controller/CLI v0.5.0 já instalados. Não instala infraestrutura cloud nem publica imagem.

## Runner e namespaces

Use uma imagem confiável com **Bash, jq, sha256sum, kubectl e a CLI iacstack v0.5.0 correspondente**, além de `/tmp` gravável pelo UID 10001. Os runners comuns de Terraform/OpenTofu não incluem kubectl; a v0.4.0 não suporta esta funcionalidade. O [guia de runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) explica como estender ferramentas; preserve avisos de terceiros e obrigações de fontes. Estenda um runner v0.5.0 publicado com kubectl ou use uma imagem confiável equivalente fornecida pelo time. Pine a imagem personalizada resultante de forma imutável; ela é separada dos runners comuns publicados.

```bash
set -euo pipefail
RUNNER_IMAGE=YOUR_TRUSTED_DAY2_RUNNER_IMAGE
docker run --rm --entrypoint bash "$RUNNER_IMAGE" -euc \
  'command -v jq kubectl sha256sum >/dev/null; iacstack kubectl run --help >/dev/null'
```

Disponibilize a imagem exata para os nós do Kubernetes antes de solicitar a stack, pelo registry autorizado ou pelo mecanismo de distribuição de imagens do seu cluster. Isole o exemplo em namespaces dedicados, confirme o contexto atual do kubeconfig e configure a mesma referência no template. O template usa IfNotPresent; não exige Never. Se precisar de um ambiente descartável, use o [quickstart local]({{< relref "/docs/getting-started/quickstart" >}}).

Inicialize uma vez os namespaces e alvos dedicados do exemplo:

{{< day2-file "setup.yaml" >}}

```bash
kubectl apply -f setup.yaml
```

O Argo deve observar `day2-operations`. O Controller mantém os padrões de **duas réplicas** e **watchAllNamespaces: true**. Uma instalação deliberadamente restrita por namespace precisa de escopo explícito de watch e permissões equivalentes; este exemplo não muda esses padrões.

## Permissões e confiança

O runner só consulta/altera os ConfigMaps `local-a` e `local-b` em `day2-targets`. Ele lê apenas a stack `local-day2` e pode aplicar patch no status dela; a escrita de resultados Argo fica no namespace de operação. É código confiável de plataforma, não uma política que limite patch exclusivamente a claim. O claim real ainda valida tentativa, UID e autorização antes da mutação.

Nenhum Role genérico de solicitante é instalado. O mantenedor precisa de get na stack e create/get em pedidos; ler status do pedido não requer Argo. Antes de delegar criação, estabeleça autorização efetiva de alvo. [Contrato de API](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md) (em inglês).

Reaplicar o setup reinicializa os dados dos alvos; não resete um experimento ativo. Volte a [workflow → alias → stack]({{< relref "/docs/tutorials/ondemand-day2" >}}).

## Limpeza

Depois que todas as tentativas terminarem, use o teardown do lab dedicado ou remova somente os namespaces criados para o exemplo. Excluir a stack retém os ConfigMaps. A retenção de pedidos terminais pertence ao mantenedor; preserve a evidência necessária antes de remover o namespace de operação.

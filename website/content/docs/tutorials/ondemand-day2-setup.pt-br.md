---
title: Prepare o exemplo local OnDemand
linkTitle: Setup opcional Day 2
description: Runner personalizado, namespaces dedicados e permissões por alvo nomeado.
weight: 65
---

**Laboratório histórico.** Mantenha as versões fixadas em conjunto. Para uma instalação nova, use o [Quickstart]({{< relref "/docs/getting-started" >}}).

O [guia de Day 2]({{< relref "/docs/tutorials/ondemand-day2" >}}) começa pelo workflow. Este setup assume Argo e Controller/CLI v0.8.5 já instalados. Não instala infraestrutura cloud nem publica imagem.

## Runner e namespaces

Use uma imagem confiável com **Bash, jq, sha256sum, kubectl e a CLI iacstack v0.8.5 correspondente**, além de `/tmp` gravável pelo UID 10001. Os runners comuns de Terraform/OpenTofu não incluem kubectl. O [guia de runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) explica como estender ferramentas; preserve avisos de terceiros e obrigações de fontes. Estenda um runner v0.8.5 publicado com kubectl ou use uma imagem confiável equivalente fornecida pelo time. Fixe a imagem personalizada resultante de forma imutável; ela é separada dos runners comuns publicados.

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

O runner só pode consultar e alterar os ConfigMaps `local-a` e `local-b` em `day2-targets`. Ele lê `local-day2` e cria `iacstackclaims` em `day2-operations`. O Argo baixa os scripts do Git em uma revisão fixa. Permita acesso ao repositório.

Nenhum Role genérico de solicitante é instalado. O mantenedor precisa de get na stack e create/get em pedidos; ler status do pedido não requer Argo. Antes de delegar criação, estabeleça autorização efetiva de alvo. [Contrato de API](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md) (em inglês).

Reaplicar o setup reinicializa os dados dos alvos; não resete um experimento ativo. Volte a [workflow → alias → stack]({{< relref "/docs/tutorials/ondemand-day2" >}}).

## Limpeza

Depois que todas as tentativas terminarem, use o teardown do lab dedicado ou remova somente os namespaces criados para o exemplo. Excluir a stack retém os ConfigMaps. A retenção de pedidos terminais pertence ao mantenedor; preserve a evidência necessária antes de remover o namespace de operação.

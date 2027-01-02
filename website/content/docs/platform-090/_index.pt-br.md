---
title: "Guia histórico · v0.9.0"
linkTitle: "Guia histórico · v0.9.0"
weight: 19
description: Peça um conjunto de stacks, investigue uma mudança de saída e saiba quando é seguro prosseguir.
---

**Usando a v0.9.2?** Comece por [Sua primeira Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}}). Se você já usa a 0.9.0, veja [como atualizar]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}}) e [como ler o novo status]({{< relref "/docs/reference/operator-cli#operational-status" >}}). Os exemplos abaixo preservam os requisitos da v0.9.0.

**[Controller v0.9.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0)** · **As duas extensões, Composition e Output Contracts V2, começam desligadas.** Você pode continuar operando stacks diretas com as integrações existentes. O [guia de início rápido]({{< relref "/docs/getting-started/quickstart" >}}) ensina o fluxo básico e não instala essas extensões.

[Instale a CLI v0.9.0 para Linux, Windows ou macOS]({{< relref "/docs/platform-090/installation#cli" >}})

| Quero… | Por onde começar | Resultado esperado |
|---|---|---|
| Pedir um banco ou um ambiente web | [Enviar uma composição]({{< relref "/docs/platform-090/composition" >}}) | Um pai, uma linha por filha e quem deve agir |
| Descobrir qual serviço precisa de verificação após uma mudança de rede | [Consultar o impacto das saídas]({{< relref "/docs/platform-090/impact" >}}) | Impacto e resultado do Check separados por consumidor |
| Preparar um destino ou voltar à 0.8.7 | [Roteiro de operação]({{< relref "/docs/platform-090/installation" >}}) | Perfil, permissões e condições para interromper a operação |

## Comece em um destino de teste isolado

Use `kubectl` com um contexto confiável e a CLI correspondente ao Controller. Para revisar o código, use Go 1.26.12 na raiz do [checkout conferido](https://github.com/iacstack/iac-stack-controller/tree/a9a4388f424331988d95db924b5165f1f4cdeb76). O diretório temporário preserva o plugin instalado. Abra um terminal limpo, sem outro plugin que assuma o mesmo comando.

```sh
BIN=$(mktemp -d)
go build -mod=readonly -o "$BIN/kubectl-iacstack" ./cmd/iacstack
export PATH="$BIN:$PATH"
kubectl iacstack composition --help
```

Para experimentar sem um cluster instalado, use os binários locais `kube-apiserver` e `etcd` do envtest Kubernetes 1.33 em `KUBEBUILDER_ASSETS` e `kubectl` no PATH. Na raiz do checkout, execute o teste abaixo. Ele cria uma API descartável, instala os CRDs e testa o pedido de banco e a consulta de impacto em um grafo local. Confira `PASS` e `envtest stopped`. `SKIP` indica pré-requisito ausente. O ambiente termina no fim do teste, sem motor de workflows. Os exemplos interativos seguintes requerem uma instalação de teste administrada.

```sh
go test -mod=readonly -count=1 -v ./tests/contract -run '^TestLocalPlatformPlugin$'
```

Confirme com a plataforma o contexto, os namespaces de instalação e destino e a revisão autorizada. Nos exemplos, o manager está em `platform` e o destino é `payments`. Pare se o contexto atual divergir do aprovado. Defina ambos os namespaces fora dos dados do pedido.

```sh
kubectl config current-context
export IACSTACK_INSTALLATION_NAMESPACE=platform
kubectl -n "$IACSTACK_INSTALLATION_NAMESPACE" get configmap iacstack-capabilities -o jsonpath='{.data.capabilities\.json}'
```

Leia `iacstack.io/capabilities/v1`. Confira `controllerVersion=v0.9.0`, o `configRevision` combinado, a **string** `"history":"disabled"` e `readyUntil` em UTC dentro dos próximos 180 segundos. O líder renova o registro a cada minuto. Uma instalação só com stacks diretas pode não ter esse ConfigMap.

- Para um pedido de catálogo, exija `composition=v1alpha1` e `catalog=v1`. Para consultar impacto por saída, exija `outputContracts=v2`. A ativação é independente.
- Se o registro estiver ausente, proibido, vencido ou inconsistente, interrompa o fluxo afetado. Peça ao operador que confira líder, relógio, revisão e permissão de GET pelo nome. Nunca mude de destino ou reenvie em outro formato.

## O que foi testado

O Controller e a CLI foram exercitados em clusters Kind descartáveis com Argo Workflows e Tekton Pipelines, cada um com Terraform e OpenTofu. Os testes verificaram efeitos em recursos controlados. EKS, recursos AWS e uma instalação integrada do Backstage ficaram fora dessa validação. Confira a compatibilidade do portal antes de conectá-lo. As [amostras de contrato](https://github.com/iacstack/iac-stack-controller/tree/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1) usam commits e horários fictícios. Nunca transfira horários ou credenciais de teste para a instalação real.

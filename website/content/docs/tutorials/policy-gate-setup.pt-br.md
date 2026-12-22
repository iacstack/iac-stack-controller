---
title: Prepare o ambiente do exemplo Policy Gate
linkTitle: Setup opcional do Gate
description: Runner, Kind, namespaces e permissões separados do aprendizado do workflow.
weight: 37
---

O [guia de integração]({{< relref "/docs/tutorials/policy-gate" >}}) começa pelo workflow. Esta página prepara a infraestrutura opcional para executá-lo sem usar um cluster existente.

## Runner do exemplo

O runner inclui Terraform ou OpenTofu, a CLI IaC Stack v0.4.0, Gate v1.1.0, kubectl e os scripts pequenos do pacote. A imagem deriva de runners públicos fixados; o builder verifica o binário Gate e não publica imagens.

{{< policy-gate-file "Dockerfile" >}}

Para usar seu próprio runtime, mantenha o contrato de outputs e ajuste `runner-image`, fonte, backend e permissões. O módulo empacotado está fixado a uma revisão Git; a revisão da imagem/exemplo é registrada separadamente.

## Kind descartável

Pré-requisitos: Bash, Linux/WSL amd64, Docker, Kind, kubectl, Helm, curl e Git no PATH. [Baixe o pacote]({{< site-asset "examples/policy-gate/source.zip" >}}), extraia e execute na pasta extraída:

```bash
set -euo pipefail
ENGINE=terraform # ou opentofu
EXAMPLE_REVISION={{< policy-gate-revision >}}
IMAGE=iacstack-policy-example-${ENGINE}:example
RUN=policy-gate-$(date -u +%Y%m%d%H%M%S)
bash build-runner.sh "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
bash kind-example.sh up "$RUN" "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
source "${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)/$RUN/use.sh"
```

O setup seleciona o manifest estático do motor e substitui apenas a imagem configurável. Instala Argo e Controller por versões verificadas, cria kubeconfig exclusivo e espera readiness. Não usa AWS, cluster anterior ou renderer. Mantenha os arquivos de run fora do site/Git.

Este laboratório geral usa os padrões publicados: `replicaCount: 2` e `controller.watchAllNamespaces: true`. A eleição de líder coordena as réplicas. Experimentos restritos a um namespace ou com uma réplica exigem override intencional; mantenha RBAC adequado aos namespaces usados.

{{< policy-gate-file "controller-values.yaml" >}}

O ambiente fornece `policy-runner` e permissões restritas de transporte, alvo e state. O runner é código confiável da plataforma; patch de status não é admission claim-only. [RBAC completo]({{< site-asset "examples/policy-gate/rbac.yaml" >}}).

Volte ao [passo 1 do guia]({{< relref "/docs/tutorials/policy-gate" >}}) para ler/instalar os objetos e executar os três caminhos. Para a rota CLI de aprovação, instale também uma Argo CLI compatível com o runtime.

## Cleanup

```bash
bash kind-example.sh down "$RUN"
```

Remove apenas o Kind pertencente ao run. Imagens/downloads verificados ficam como cache local. No seu ambiente real, use o procedimento de teardown do time; não substitua values, credenciais ou permissões de outra instalação por estes exemplos.

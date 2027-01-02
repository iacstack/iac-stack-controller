---
title: Prepare o ambiente do exemplo Policy Gate
linkTitle: Setup opcional do Gate
description: Prepare o runner, os namespaces e as permissões no Kubernetes.
weight: 37
---

O [guia de integração]({{< relref "/docs/tutorials/policy-gate" >}}) começa pelo workflow. Esta página explica como preparar o exemplo em seu cluster Kubernetes existente ou em um ambiente descartável opcional.

## Runner do exemplo

Para a v0.9.2, use uma imagem aprovada com CLI do runner da mesma versão, Terraform ou OpenTofu, Gate, kubectl e os scripts do exemplo. O pacote de demonstração fixa versões próprias do controller e do runner. Mantenha esse ambiente isolado dos quickstarts.

{{< policy-gate-file "Dockerfile" >}}

Para usar seu próprio runtime, mantenha o contrato de outputs e ajuste `runner-image`, fonte, backend e permissões. O módulo empacotado está fixado a uma revisão Git; a revisão da imagem/exemplo é registrada separadamente.

## Cluster Kubernetes existente

Em um cluster autorizado, confirme a instalação do controller e do Argo, e se o Argo observa o namespace de execução. Baixe o pacote de exemplo, construa o runner escolhido com `build-runner.sh` e disponibilize a imagem pelo registry ou pelo mecanismo de distribuição do seu cluster. Configure `runner-image` no WorkflowTemplate com a referência disponível aos nós. Use os manifests de namespaces e RBAC do pacote apenas nos namespaces de exemplo que você controla, revise a ServiceAccount e mantenha os aliases existentes ao registrar o novo alias. O módulo de exemplo usa ConfigMaps no Kubernetes; para infraestrutura cloud real, configure as identidades, backend e rede do seu workflow. Volte ao [guia de integração]({{< relref "/docs/tutorials/policy-gate" >}}) para instalar o template, registrar o alias e criar a stack.

## Ambiente local descartável com Kind (opcional)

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

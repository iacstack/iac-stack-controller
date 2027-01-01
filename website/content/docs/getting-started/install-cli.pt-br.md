---
title: Instale o kubectl iacstack
linkTitle: Instale a CLI
description: Gere workflows para Argo ou Tekton e revise planos no terminal.
weight: 11
---

Escolha a versão do roteiro. A CLI é um plugin do `kubectl`. Instalar o plugin no seu computador não altera o cluster.

- **Composition no Kind ou Controller 0.9.1:** siga os passos abaixo.
- **Stack individual no Kind, EKS, Ansible ou laboratório do Backstage:** [instale a v0.8.5](#plugin-download). Esses exemplos usam a mesma versão do chart.
- **Mantendo a 0.9.0:** [consulte o guia dessa versão]({{< relref "/docs/platform-090/installation#cli" >}}).

## Instale a CLI v0.9.1 {#cli-091}

Abra uma pasta vazia com `kubectl` disponível e escolha o sistema em que ele roda. No WSL, use **Linux**. O exemplo mantém o binário e os avisos de licença juntos. O caminho vale só para o terminal atual.

{{< install-091 >}}

**Próximo passo:** [Sua primeira Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}}). Se você já opera a 0.9.0, siga a [ordem de atualização do cluster]({{< relref "/docs/operations/helm-lifecycle#upgrade-091" >}}).

## Instalação da v0.8.5 {#plugin-download}

Com o `kubectl` instalado, abra uma pasta vazia e selecione seu sistema. No WSL, escolha **Linux**.

{{< plugin-install >}}

## Próximos passos {#plugin-related}

Escolha seu laboratório em [Kind ou Kubernetes existente]({{< relref "/docs/getting-started/quickstart" >}}) ou [EKS]({{< relref "/docs/eks-labs/s3" >}}). Para criar seu próprio modelo, veja como [gerar e validar um workflow]({{< relref "/docs/getting-started/generate" >}}).

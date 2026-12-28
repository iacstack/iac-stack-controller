---
title: Instale o kubectl iacstack
description: Gere workflows para Argo ou Tekton e revise planos no terminal.
weight: 11
---

O plugin `kubectl iacstack` gera workflows a partir de modelos de referência e valida o contrato do IaC Stack. Você pode acompanhar a execução, ler o plano e aprovar ou rejeitar mudanças sem conhecer a sintaxe do Argo ou do Tekton.

## Instalação da v0.8.5 {#plugin-download}

Com o `kubectl` instalado, abra uma pasta vazia e selecione seu sistema. No WSL, escolha **Linux**.

{{< plugin-install >}}

## Próximos passos {#plugin-related}

Escolha seu laboratório em [Kind]({{< relref "/docs/getting-started/quickstart" >}}), [Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) ou [EKS]({{< relref "/docs/eks-labs/s3" >}}). Para criar seu próprio modelo, veja como [gerar e validar um workflow]({{< relref "/docs/getting-started/generate" >}}).

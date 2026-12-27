---
title: Prepare o sandbox EKS
description: Configure armazenamento EBS, identidade do workflow e acesso à revisão do quickstart manual.
weight: 11
---

O [lab anterior EKS com PVC]({{< relref "/docs/eks-labs" >}}#setup) inclui toda a preparação e a limpeza. Use conta e cluster exclusivos do lab. Mantenha aberto o terminal original do operador.

- [Confira cluster e conta]({{< relref "/docs/eks-labs" >}}#identity).
- [Confira o EBS e instale o Argo]({{< relref "/docs/eks-labs" >}}#storage).
- [Revise a confiança da role IAM e as permissões EC2]({{< relref "/docs/eks-labs" >}}#trust).
- [Associe o Pod Identity]({{< relref "/docs/eks-labs" >}}#pod-identity).
- [Instale o controller]({{< relref "/docs/eks-labs" >}}#controller).

## Permissões de revisão {#reviewer}

[Confira o acesso com a identidade de revisão]({{< relref "/docs/eks-labs" >}}#reviewer) após instalar o controller. Use a identidade do operador para enviar a stack.

---
title: Limpe o laboratório manual do EKS
description: Confira a destruição antes de remover o volume de state e revogue o acesso temporário.
weight: 13
---

Use a sessão original do operador e os identificadores registrados no lab. `Retain` mantém o grupo na AWS se você apagar apenas a stack.

- **Criação manual concluída.** [Solicite a destruição e revise o novo plano]({{< relref "/docs/eks-labs" >}}#cleanup).
- **Criação rejeitada.** [Confira a rejeição e a ausência de recursos]({{< relref "/docs/eks-labs/manual-reject" >}}#verify-rejection).
- **Destruição rejeitada, com falha ou incerta.** Pare. Preserve state e permissões até conferir o grupo real e a execução.

## Após a destruição bem-sucedida {#verify-destroy}

[Confirme a destruição e remova o state]({{< relref "/docs/eks-labs" >}}#verify-destroy) somente para o UID de stack registrado e zero grupos na AWS.

## Revogue o acesso {#revoke}

[Revogue associação, política e role temporárias]({{< relref "/docs/eks-labs" >}}#revoke) e remova as releases do lab. Confira cobranças por armazenamento retido.

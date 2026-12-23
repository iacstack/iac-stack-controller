---
title: Aprovação e permissões
description: Separe o pedido, a decisão de revisão e a permissão para executar.
weight: 6
---

Criar uma `IaCStack` ou pedir reconciliação nunca concede aprovação. O workflow define se pode aplicar direto, se aplica apenas quando a política permite ou se precisa esperar uma pessoa. Uma agenda ou pedido externo não pula essa decisão.

| Modo | Quem decide e onde |
| --- | --- |
| Aprovação nativa do Argo | O workflow espera em uma etapa de pausa do Argo (`suspend`). Isso é diferente de `spec.suspend` da IaCStack, que impede novas execuções. Um operador autorizado retoma a execução pela interface ou pela CLI do Argo. A interface é opcional, mas a permissão para operar aquele Workflow é necessária. |
| Aprovação gerenciada (opcional) | O workflow configurado espera uma decisão sobre o plano salvo daquela tentativa. Envie a decisão pelo Kubernetes, por exemplo pelo terminal. Enviar a decisão não exige permissão para editar o Workflow nem abrir a interface do Argo. Para revisar o plano, abra pelo Argo o relatório salvo. Ele pode ficar num repositório privado de artefatos suportado pelo Argo; a identidade de leitura configurada no Argo Server pode recuperá-lo sem dar ao revisor credenciais diretas do storage. |
| Política ou aplicação direta | O workflow aplica a política configurada ou roda sem aprovação humana. Uma política negada não é aprovação pendente e não autoriza o apply. |

Na aprovação gerenciada, dê a quem solicita apenas as permissões necessárias sobre stacks ou pedidos de reconciliação. Dê a quem aprova leitura da stack e permissão de `create` em `iacstackapprovals.iacstack.io` naquele namespace, sem escrita em Workflows nem no status da stack. Use namespaces separados para grupos de aprovação distintos. Logs e artefatos têm permissões próprias. Consulte [RBAC, identidade e permissões]({{< relref "/docs/operations/rbac-identity" >}}) para separar identidades Kubernetes e acesso ao provedor/storage. [Veja como configurar e enviar a aprovação pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it).

A revisão de um PR pode controlar o que chega ao Git, mas não aprova uma execução em andamento. Não há integração nativa de aprovação via Slack ou PR. Para saber se há uma aprovação pendente, comece pelo [diagnóstico da stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

**Próximo passo:** [Experimente um fluxo de aprovação nativa em um lab local]({{< relref "/docs/kind-labs" >}}).

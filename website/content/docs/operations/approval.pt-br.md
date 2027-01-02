---
title: Aprovação e permissões
description: Separe o pedido, a decisão de revisão e a permissão para executar.
weight: 6
---

Criar uma `IaCStack` ou pedir reconciliação nunca concede aprovação. O workflow define se pode aplicar direto, se aplica apenas quando a política permite ou se precisa esperar uma pessoa. Uma agenda ou pedido externo não pula essa decisão.

**Na v0.9.2**, `Approved` significa que a decisão foi aceita. Se a entrega ainda estiver pendente, aguarde em vez de aprovar outra vez. `Awaiting authorization` indica que o workflow ainda espera autorização técnica para alterar o recurso. [Confira a decisão e o resultado separadamente]({{< relref "/docs/reference/operator-cli#operational-status" >}}).

| Modo | Quem decide e onde |
| --- | --- |
| Aprovação nativa do Argo | O workflow espera em uma etapa de pausa do Argo (`suspend`). Isso é diferente de `spec.suspend` da IaCStack, que impede novas execuções. Um operador autorizado retoma a execução pela interface ou pela CLI do Argo. A interface é opcional, mas a permissão para operar aquele Workflow é necessária. |
| Aprovação gerenciada (opcional) | A decisão `IaCStackApproval` cobre um único plano e tentativa. Use `kubectl iacstack plan` para revisar o preview antes de aprovar ou recusar. O leitor precisa de acesso à evidência vinculada. |
| Política ou aplicação direta | O workflow aplica a política configurada ou roda sem aprovação humana. Uma política negada não é aprovação pendente e não autoriza o apply. |

Nos guias Manual da v0.9.2, o Argo publica o texto no Workflow. Artefatos externos podem exigir acesso HTTPS e token do Argo. No [Tekton]({{< relref "/docs/reference/tekton-roles" >}}), o leitor verifica o Secret específico e o CustomRun recebe a mesma decisão. O sinal RequireApproval bloqueia apply se o gate for pulado. Preserve o claim técnico antes de alterar infraestrutura.

Na aprovação gerenciada, dê a quem solicita apenas as permissões necessárias sobre stacks ou pedidos de reconciliação. Dê a quem aprova leitura da stack e permissão de `create` em `iacstackapprovals.iacstack.io` naquele namespace, sem escrita em Workflows nem no status da stack. Use namespaces separados para grupos de aprovação distintos. Logs e artefatos têm permissões próprias. Consulte [RBAC, identidade e permissões]({{< relref "/docs/operations/rbac-identity" >}}) para separar identidades Kubernetes e acesso ao provedor/storage. [Veja como configurar e enviar a aprovação pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it).

A revisão de um PR pode controlar o que chega ao Git, mas não aprova uma execução em andamento. Não há integração nativa de aprovação via Slack ou PR. Para saber se há uma aprovação pendente, comece pelo [diagnóstico da stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

**Próximo passo:** [Experimente um fluxo de aprovação nativa em um lab local]({{< relref "/docs/kind-labs" >}}).

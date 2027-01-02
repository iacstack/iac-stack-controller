---
title: Aprovação e permissões
description: Separe o pedido, a decisão de revisão e a permissão para executar.
keywords: ["governança", "aprovação", "controle de acesso"]
weight: 6
---

Criar uma `IaCStack` ou pedir reconciliação nunca concede aprovação. O workflow define se pode aplicar direto, se aplica apenas quando a política permite ou se precisa esperar uma pessoa. Uma agenda ou pedido externo não pula essa decisão.

## Quem pode solicitar, aprovar e aplicar uma mudança?

Em um workflow com aprovação gerenciada e autorização técnica, a plataforma pode separar estas responsabilidades.

| Papel | Responsabilidade |
| --- | --- |
| Plataforma | Registra workflows confiáveis e identidades de execução. Limita o acesso com [RBAC e políticas de admissão]({{< relref "/docs/operations/rbac-identity" >}}). |
| Solicitante | Envia uma Stack ou um pedido de catálogo e acompanha o status. |
| Workflow | Gera o plano. Uma [política opcional com OPA]({{< relref "/docs/tutorials/policy-gate" >}}) pode liberar, negar ou exigir revisão. |
| Revisor | Confere o plano e a execução, depois aprova ou rejeita aquele plano para aquela tentativa. Uma nova tentativa exige nova revisão. |
| Controller e runner | O controller autoriza a tentativa. O runner confirma essa autorização antes da escrita, aplica o plano salvo com suas próprias permissões e verifica o resultado. |

**Na v0.9.2**, `Approved` significa que a decisão foi aceita. Se a entrega ainda estiver pendente, aguarde em vez de aprovar outra vez. `Awaiting authorization` indica que o workflow ainda espera autorização técnica para alterar o recurso. [Confira a decisão e o resultado separadamente]({{< relref "/docs/reference/operator-cli#operational-status" >}}).

## Escolha o modo de aprovação

| Modo | Quem decide e onde |
| --- | --- |
| Aprovação nativa do Argo | O workflow espera em uma etapa de pausa do Argo (`suspend`). Isso é diferente de `spec.suspend` da IaCStack, que impede novas execuções. Um operador autorizado retoma a execução pela interface ou pela CLI do Argo. A interface é opcional, mas a permissão para operar aquele Workflow é necessária. |
| Aprovação gerenciada (opcional) | A decisão `IaCStackApproval` cobre um único plano e tentativa. Use `kubectl iacstack plan` para revisar o preview antes de aprovar ou recusar. O leitor precisa de acesso à evidência vinculada. |
| Política ou aplicação direta | O workflow aplica a política configurada ou roda sem aprovação humana. Uma política negada não é aprovação pendente e não autoriza o apply. |

Nos guias Manual da v0.9.2, o Argo publica o texto no Workflow. Artefatos externos podem exigir acesso HTTPS e token do Argo. No [Tekton]({{< relref "/docs/reference/tekton-roles" >}}), o leitor verifica o Secret específico e o CustomRun recebe a mesma decisão. O sinal RequireApproval bloqueia apply se o gate for pulado. Preserve o claim técnico antes de alterar infraestrutura.

Na aprovação gerenciada, dê a quem solicita apenas as permissões necessárias sobre stacks ou pedidos de reconciliação. Dê a quem aprova leitura da stack e permissão de `create` em `iacstackapprovals.iacstack.io` naquele namespace, sem escrita em Workflows nem no status da stack. Use namespaces separados para grupos de aprovação distintos. Logs e artefatos têm permissões próprias. Consulte [RBAC, identidade e permissões]({{< relref "/docs/operations/rbac-identity" >}}) para separar identidades Kubernetes e acesso ao provedor/storage. [Veja como configurar e enviar a aprovação pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it).

A revisão de um PR pode controlar o que chega ao Git, mas não aprova uma execução em andamento. Não há integração nativa de aprovação via Slack ou PR. Para saber se há uma aprovação pendente, comece pelo [diagnóstico da stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

[Revise um plano no Kind]({{< relref "/docs/getting-started/quickstart#review" >}}) · [Compare com a aprovação nativa do Argo no laboratório anterior]({{< relref "/docs/kind-labs" >}})

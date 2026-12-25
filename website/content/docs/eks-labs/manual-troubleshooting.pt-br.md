---
title: Diagnostique o laboratório EKS com volume
description: Confira o workflow, o volume de state, o Pod Identity e a decisão gerenciada.
weight: 14
---

Use o mesmo terminal. Confira a execução e o nome da etapa. Quando um nome se repetir, selecione o `NODE_ID` com `--node`. Mantenha toda a saída privada.

```bash
kubectl iacstack list -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack artifacts "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
kubectl -n "$ARGO_NS" get pods,pvc
```

| Sintoma | Verificação |
|---|---|
| PVC `Pending` | Com `WaitForFirstConsumer`, aguarde o primeiro pod. Confira StorageClass, eventos de agendamento e disponibilidade de nós na zona do volume. Preserve o state. |
| `AccessDenied` | Confira conta, região, conta de serviço do runner, role e tags de sessão no [preparo]({{< relref "/docs/eks-labs/manual-setup" >}}). |
| Falha no claim | Confira a RoleBinding `iacstack-sg-claim` em `platform-system` para `argo-workflows/iacstack-aws-sg`. |
| Aprovação ausente ou digest inválido | Confira `manual-aws-sg`, versão do runner, UID do Workflow e acesso do revisor. Pare e repita a [revisão]({{< relref "/docs/eks-labs" >}}#review) somente após corrigir a divergência. Nunca altere nós do Argo para aprovar. |
| `ExecutionMissing` | Preserve o state. Confirme o encerramento e verifique o EC2 antes de considerar nova tentativa. |

## Privilégio mínimo {#least-privilege}

A política de exemplo ainda precisa de testes no EKS. Preserve `Project=iacstack-lab` e `Purpose=aws-sg-validation` até a destruição. Em caso de negativa, identifique a ação, o recurso e a condição antes de revisar a política. Em produção, restrinja as ações do EC2 ao necessário para o módulo e o provider. Limite região, VPC, recursos e tags quando houver suporte. Teste acessos permitidos e negados separadamente. Restrinja quem pode executar pods, montar o state e ler Workflows. Siga as [boas práticas do IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html).

## Outros cenários {#como-ler-os-arquivos-do-lab}

Os guias de [aprovação nativa]({{< relref "/docs/eks-labs/manual-approval" >}}), [apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) e [OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) usam outra preparação. Para reproduzi-los em um ambiente separado, siga o [guia anterior](https://github.com/iacstack/iac-stack-controller/blob/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31/website/content/docs/eks-labs/_index.pt-br.md). No passo 2 daquele guia, substitua a diretiva `lab-assets` pela extração de `website/static/examples/eks-lab` do [arquivo da mesma revisão](https://github.com/iacstack/iac-stack-controller/archive/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31.zip).

---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

**IaC Stack v0.8.0**

Escolha um guia e siga até a limpeza. Use [o plugin]({{< relref "/docs/getting-started/install-cli" >}}) para revisar o plano e aprovar ou rejeitar a mudança. Use o plugin, o chart e o runner da v0.8.0 juntos.

| Ambiente | Argo Workflows | Tekton experimental |
| --- | --- | --- |
| Kind · PVC | [Criar ServiceAccount]({{< relref "/docs/getting-started/quickstart" >}}) | [Criar ServiceAccount]({{< relref "/docs/getting-started/tekton-kind" >}}) |
| Kubernetes · StorageClass | [Criar ServiceAccount]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Criar ServiceAccount]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) |
| EKS · S3 | [Criar Security Group]({{< relref "/docs/eks-labs/s3" >}}) | [Criar Security Group]({{< relref "/docs/getting-started/tekton-eks" >}}) |

Comece pelo Kind para testar sem AWS. No Kubernetes, escolha uma classe de armazenamento disponível. Os dois roteiros usam OpenTofu. No EKS, o Terraform cria um Security Group sem regras. O S3 guarda o estado e, no Argo, os artefatos privados. Use uma conta de laboratório. Há custos de AWS.

A aprovação vale para o plano revisado. Antes de alterar o recurso, o runner ainda precisa obter a autorização técnica do controller e confirmar o claim.

## A mesma jornada em todos os ambientes

1. Confira o ambiente e instale a CLI.
2. Prepare o motor, controller, identidade de execução e backend de state.
3. Inspecione e registre o WorkflowTemplate ou a Pipeline.
4. Envie a intenção da stack.
5. Revise e aprove o plano atual.
6. Confira a execução e o recurso real.
7. Observe o drift opcionalmente, depois solicite a destruição e limpe somente os recursos do lab.

Escolha **Argo + Kind** para a primeira execução sem AWS ou build de runner próprio. O Tekton é experimental e exige uma imagem de runner e um kit revisado preparados pela plataforma antes do roteiro curto do operador; esse preparo faz parte da primeira instalação, não é uma ação automática.

## O que você vai registrar

- **Argo** usa um WorkflowTemplate pronto da versão. Revise o YAML e registre o template antes de criar a stack. No EKS, confira o plano privado pelo Argo Server.
- **Tekton** usa a CLI para gerar a Pipeline. Complete o [preparo da plataforma]({{< relref "/docs/getting-started/tekton-setup" >}}), teste o contrato e faça o commit da Pipeline antes de enviar a intenção.

Para [gerar um workflow localmente]({{< relref "/docs/getting-started/generate" >}}), escolha o motor e o backend. O teste local dispensa acesso ao cluster.

## Configuração e próximos passos

[Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}) · [Aprovação e permissões]({{< relref "/docs/operations/approval" >}})

Depois de entender a aprovação, compare [Direct, OPA e drift]({{< relref "/docs/labs" >}}), [reconciliação periódica]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).

Para administrar a plataforma, consulte [identidade e RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [arquitetura]({{< relref "/docs/architecture" >}}) e [registro de workflows]({{< relref "/docs/tutorials/create-workflow" >}}).

---
title: Laboratórios
description: Escolha um laboratório local ou execute o Terraform na AWS com o EKS.
weight: 10
no_list: true
---

[EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Laboratório de servidor web]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})

Comece pelos [Quickstarts]({{< relref "/docs/getting-started" >}}). Nos laboratórios com Terraform, escolha Argo Workflows ou Tekton Pipelines. O laboratório de Composition usa Argo Workflows.

## Laboratórios locais com Kind {#labs-locais-com-kind}

**Pré-requisitos** — Docker, Kind, kubectl, Helm 3+, Bash, unzip e sha256sum em Linux/amd64. Os exercícios legados com ConfigMap usam também Git, curl e jq.

| Quero… | Receita |
| --- | --- |
| Rodar a primeira stack | [Revise o plano do Terraform para o NGINX]({{< relref "/docs/getting-started/quickstart" >}}). |
| Solicitar infraestrutura no portal | [Lab · Backstage]({{< relref "/docs/labs/backstage" >}}) · Golden Paths |
| Pedir dois serviços e corrigir o drift de um deles | [Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}}) |
| Comparar workflows históricos com PVC · v0.8.5 | [Aplicação direta]({{< relref "/docs/kind-labs/direct-apply" >}}) · [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}). |
| Testar sem revisão manual | [Aplicação direta com Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}). |
| Revisar um plano no Argo | [Pause e aprove ou rejeite]({{< relref "/docs/kind-labs" >}}#1-aprovação-manual). É a aprovação nativa do Argo. |
| Aplicar uma política | [Compare decisões de permissão e bloqueio do OPA]({{< relref "/docs/kind-labs" >}}#2-governança-com-opa). |
| Observar drift e reconciliação | [Altere um ConfigMap fora do workflow]({{< relref "/docs/kind-labs" >}}#3-altere-um-configmap-fora-do-workflow) e veja a correção. |
| Disparar outra execução | [Reconcilie um ConfigMap por agenda ou pela API do Kubernetes]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). O pedido não pula aprovação; não é um gatilho nativo de eventos externos. |

Para continuar o NGINX, siga o [teste de drift do Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified). Os tutoriais de [drift com OpenTofu]({{< relref "/docs/tutorials/manual-drift" >}}) e [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}) têm um ambiente separado.

O Quickstart Kind registra a decisão em `IaCStackApproval`. Apenas o exercício separado de aprovação nativa usa o formulário do Argo. [Contrato de aprovação gerenciada](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md)

**[Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** configura a página no volume do NGINX com aprovação manual e verificação do resultado.

## Laboratórios na AWS com EKS {#labs-na-aws-com-eks}

Para criar um bucket S3 privado com aprovação manual, siga o [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}) até a limpeza. No passo 2, escolha Argo ou Tekton. Use uma conta descartável. Há custos de AWS.

### Exercícios anteriores (fora do Quickstart)

Nos **laboratórios da v0.8.5**, use o preparo com PVC em um sandbox novo para [aplicação direta sem revisão humana]({{< relref "/docs/eks-labs/direct-apply" >}}) ou [decisões do OPA com revisão gerenciada e bloqueio]({{< relref "/docs/eks-labs/opa-governance" >}}). Siga a limpeza do cenário escolhido.

Use a [preparação dos cenários anteriores]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#como-ler-os-arquivos-do-lab) em um cluster separado. Os exercícios abaixo usam outra configuração.

- [Relatório HTML e aprovação nativa no Argo]({{< relref "/docs/eks-labs/manual-approval" >}}).
- [Limpe os recursos do laboratório]({{< relref "/docs/eks-labs/cleanup" >}}) após a execução.

O vídeo de reconciliação da EC2 ilustra o drift. Para praticar localmente, [use o exemplo do NGINX]({{< relref "/docs/getting-started/quickstart#verified" >}}).

{{< alpha-guide "labs/composable" >}}

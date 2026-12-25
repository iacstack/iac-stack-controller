---
title: Laboratórios
description: Escolha um lab local sem conta de nuvem ou rode Terraform na AWS em um EKS de sandbox existente.
weight: 10
---

Escolha uma prévia da v0.7.0. Aguarde a homologação e a publicação dos pacotes. Os três guias usam aprovação manual com plano em texto.

1. [Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) — crie uma ServiceAccount em um cluster de teste.
2. [Kind do zero]({{< relref "/docs/getting-started/quickstart" >}}) — crie um cluster local descartável sem AWS.
3. [EKS em sandbox]({{< relref "/docs/eks-labs" >}}) — provisione um Security Group real com Terraform.

## Labs locais com Kind

**Pré-requisitos** — Docker, Kind, kubectl, Helm 3+, Bash, unzip e sha256sum em Linux/amd64. Os exercícios legados com ConfigMap usam também Git, curl e jq.

| Quero… | Receita |
| --- | --- |
| Rodar a primeira stack | [Aprove ou rejeite o plano do OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}). |
| Comparar workflows com PVC em um cluster novo | [Direct]({{< relref "/docs/kind-labs/direct-apply" >}}) · [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}). |
| Testar sem revisão manual | [Apply direto com Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}). |
| Revisar um plano no Argo | [Pause e aprove ou rejeite]({{< relref "/docs/kind-labs" >}}#1-aprovação-manual). É a aprovação nativa do Argo. |
| Aplicar uma política | [Compare decisões de permissão e bloqueio do OPA]({{< relref "/docs/kind-labs" >}}#2-governança-com-opa). |
| Observar drift e reconciliação | [Altere um ConfigMap fora do workflow]({{< relref "/docs/kind-labs" >}}#3-altere-um-configmap-fora-do-workflow) e veja a correção. |
| Disparar outra execução | [Reconcilie um ConfigMap por agenda ou pela API do Kubernetes]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). O pedido não pula aprovação; não é um gatilho nativo de eventos externos. |

Depois de verificar a ServiceAccount no Kind, teste [drift]({{< relref "/docs/tutorials/manual-drift" >}}) ou [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}) antes da limpeza. Os exercícios com ConfigMap usam o laboratório Direct em separado.

O quickstart Kind registra a decisão em `IaCStackApproval`. Apenas o exercício separado de aprovação nativa usa o formulário do Argo. [Contrato de aprovação gerenciada](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md)

**Nginx e Ansible (prévia separada):** o [laboratório independente em Kind](https://github.com/iacstack/iac-stack-controller/blob/main/labs/ansible-kind/README.pt-BR.md) configura Nginx com um ConfigMap. Usa a versão anterior v0.3 e não foi homologado na v0.4. A receita de drift acima usa Terraform ou OpenTofu, não Ansible.

## Labs na AWS com EKS

Para criar um Security Group com aprovação manual, siga o [Quickstart EKS · AWS]({{< relref "/docs/eks-labs" >}}) até a limpeza. Esta prévia usa EBS para state e a API Kubernetes para revisão. Use uma conta descartável. Há custos de AWS.

### Exercícios avançados em outro ambiente

[Use backend e artefatos privados no S3]({{< relref "/docs/eks-labs/s3" >}}) em um sandbox novo.

Em um sandbox novo, use o mesmo preparo com PVC para [apply direto sem revisão humana]({{< relref "/docs/eks-labs/direct-apply" >}}) ou [decisões do OPA com revisão gerenciada e bloqueio]({{< relref "/docs/eks-labs/opa-governance" >}}). Siga a limpeza do cenário escolhido.

Use a [preparação dos cenários anteriores]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#como-ler-os-arquivos-do-lab) em um cluster separado. Os exercícios abaixo usam outra configuração.

- [Relatório HTML e aprovação nativa no Argo]({{< relref "/docs/eks-labs/manual-approval" >}}).
- [Limpe os recursos do laboratório]({{< relref "/docs/eks-labs/cleanup" >}}) após a execução.

**Sem receita executável publicada:** o vídeo de reconciliação de EC2 é uma demonstração, não a receita do Security Group; configurar EC2 via SSM e automatizar rotinas de Day 2 com AWS CLI e Bash está no plano.

{{< alpha-guide "labs/composable" >}}

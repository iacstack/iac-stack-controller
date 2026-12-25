---
title: Laboratórios
description: Escolha um lab local sem conta de nuvem ou rode Terraform na AWS em um EKS de sandbox existente.
weight: 10
---

Rode uma receita para ver o que acontece em um workflow. Escolha **Kind** para usar um cluster local descartável ou **AWS** se você já tem um EKS de sandbox. As trilhas são independentes.

**Aprovação manual em texto**

[Quickstart Kind · sem AWS]({{< relref "/docs/getting-started/quickstart" >}}) · [Quickstart EKS · AWS]({{< relref "/docs/eks-labs" >}})

## Labs locais com Kind

**Pré-requisitos** — Docker, Kind, kubectl, Helm 3+, Bash, jq e sha256sum em Linux/amd64. Os exercícios separados de apply direto e OPA usam também Git e curl.

| Quero… | Receita |
| --- | --- |
| Rodar a primeira stack | [Aprove ou rejeite o plano do OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}). |
| Testar sem revisão manual | [Apply direto com Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}). |
| Revisar um plano no Argo | [Pause e aprove ou rejeite]({{< relref "/docs/kind-labs" >}}#1-aprovação-manual). É a aprovação nativa do Argo. |
| Aplicar uma política | [Compare decisões de permissão e bloqueio do OPA]({{< relref "/docs/kind-labs" >}}#2-governança-com-opa). |
| Observar drift e reconciliação | [Altere um ConfigMap fora do workflow]({{< relref "/docs/kind-labs" >}}#3-altere-um-configmap-fora-do-workflow) e veja a correção. |
| Disparar outra execução | [Reconcilie um ConfigMap por agenda ou pela API do Kubernetes]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). O pedido não pula aprovação; não é um gatilho nativo de eventos externos. |

O quickstart Kind registra a decisão em `IaCStackApproval`. Apenas o exercício separado de aprovação nativa usa o formulário do Argo. [Contrato de aprovação gerenciada](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md)

**Nginx e Ansible (prévia separada):** o [laboratório independente em Kind](https://github.com/iacstack/iac-stack-controller/blob/main/labs/ansible-kind/README.pt-BR.md) configura Nginx com um ConfigMap. Usa a versão anterior v0.3 e não foi homologado na v0.4. A receita de drift acima usa Terraform ou OpenTofu, não Ansible.

## Labs na AWS com EKS

Para criar um Security Group com aprovação manual, siga o [Quickstart EKS · AWS]({{< relref "/docs/eks-labs" >}}) até o passo 10. A prévia inclui a criação do bucket e a limpeza. Use uma conta descartável. Há custos de AWS.

### Exercícios avançados em outro ambiente

Use a [preparação dos cenários anteriores]({{< relref "/docs/eks-labs" >}}#como-ler-os-arquivos-do-lab) em um cluster separado. Os exercícios abaixo usam outra configuração.

- [Relatório HTML e aprovação nativa no Argo]({{< relref "/docs/eks-labs/manual-approval" >}}).
- [Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}): crie um Security Group sem regras de entrada e confira pela AWS CLI.
- [Governança com OPA e drift]({{< relref "/docs/eks-labs/opa-governance" >}}): compare apply automático, bloqueio e revisão manual.
- [Limpe os recursos do laboratório]({{< relref "/docs/eks-labs/cleanup" >}}) após a execução.

**Sem receita executável publicada:** o vídeo de reconciliação de EC2 é uma demonstração, não a receita do Security Group; configurar EC2 via SSM e automatizar rotinas de Day 2 com AWS CLI e Bash está no plano.

{{< alpha-guide "labs/composable" >}}

---
title: Laboratórios
description: Escolha um lab local sem conta de nuvem ou rode Terraform na AWS em um EKS de sandbox existente.
weight: 10
---

Rode uma receita para ver o que acontece em um workflow. Escolha **Kind** para usar um cluster local descartável ou **AWS** se você já tem um EKS de sandbox. As trilhas são independentes.

**Roteiro recomendado: [aprovação manual]({{< relref "/docs/getting-started/manual-quickstart" >}}).** A receita atual de bootstrap Kind ainda usa apply direto; o novo primeiro provisionamento com gate gerenciado depende de homologação.

## Labs locais com Kind

**Pré-requisitos:** runtime de containers, Kind, kubectl, Helm 3+, curl e Bash. Use nós Linux/amd64. O quickstart não exige conta AWS nem build local de imagens.

| Quero… | Receita |
| --- | --- |
| Rodar a primeira stack | [Crie um ConfigMap e confira o resultado]({{< relref "/docs/getting-started/quickstart" >}}) com OpenTofu ou Terraform. |
| Revisar um plano no Argo | [Pause e aprove ou rejeite]({{< relref "/docs/kind-labs" >}}#1-aprovação-manual). É a aprovação nativa do Argo. |
| Aplicar uma política | [Compare decisões de permissão e bloqueio do OPA]({{< relref "/docs/kind-labs" >}}#2-governança-com-opa). |
| Observar drift e reconciliação | [Altere um ConfigMap fora do workflow]({{< relref "/docs/kind-labs" >}}#3-altere-um-configmap-fora-do-workflow) e veja a correção. |
| Disparar outra execução | [Reconcilie um ConfigMap por agenda ou pela API do Kubernetes]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). O pedido não pula aprovação; não é um gatilho nativo de eventos externos. |

**A aprovação gerenciada é outro modo.** [Revise e aprove pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it) (em inglês) com workflow configurado explicitamente, um repositório privado de artefatos do Argo e permissões de aprovação. Não é a pausa nativa do laboratório local.

**Nginx e Ansible (prévia separada):** o [laboratório independente em Kind](https://github.com/iacstack/iac-stack-controller/blob/main/labs/ansible-kind/README.pt-BR.md) configura Nginx com um ConfigMap. Usa a versão anterior v0.3 e não foi homologado na v0.4. A receita de drift acima usa Terraform ou OpenTofu, não Ansible.

## Labs na AWS com EKS

**Pré-requisitos:** EKS de sandbox já criado, com nós Linux/amd64, EKS Pod Identity, bucket S3 privado e ferramentas e permissões do [guia de preparação do EKS]({{< relref "/docs/eks-labs" >}}). As receitas usam Terraform, criam recursos reais e podem gerar custos. Elas não foram revalidadas em EKS nesta release.

- [Aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}): revise o plano HTML antes de liberar o apply.
- [Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}): crie um Security Group sem regras de entrada e confira pela AWS CLI.
- [Governança com OPA e drift]({{< relref "/docs/eks-labs/opa-governance" >}}): compare apply automático, bloqueio e revisão manual.
- [Limpe os recursos do laboratório]({{< relref "/docs/eks-labs/cleanup" >}}) após a execução.

**Sem receita executável publicada:** o vídeo de reconciliação de EC2 é uma demonstração, não a receita do Security Group; configurar EC2 via SSM e automatizar rotinas de Day 2 com AWS CLI e Bash está no plano.

{{< alpha-guide "labs/composable" >}}

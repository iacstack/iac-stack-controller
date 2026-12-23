---
title: Escolhendo um controller de IaC
description: Compare controle de workflows e adoção de infraestrutura existente entre controllers Kubernetes de IaC.
weight: 30
---

O IaC Stack Controller conecta automações Terraform/OpenTofu existentes ao lifecycle Kubernetes-native. A proposta é modernizar a orquestração sem exigir que equipes substituam módulos, state, scripts, políticas ou processos operacionais. O diferencial é **o controle do workflow pela equipe**, não apenas a existência de um controller Kubernetes.

## Compare os modelos de execução

| Dimensão | IaC Stack Controller | Tofu Controller | Burrito |
| --- | --- | --- | --- |
| Foco | Lifecycle API-first com execução definida pelo usuário | Reconciliação GitOps de OpenTofu/Terraform para Flux | Automação Terraform no Kubernetes, drift e fluxos PR/MR |
| Unidade de execução | WorkflowTemplate Argo cadastrado, selecionado por stack | Recurso Terraform e pods de runner gerenciados pelo controller | TerraformRepository, TerraformLayer e pods de runner |
| Customização | Equipe define steps, imagens, política, aprovação e backend; comunica via contrato | Runners configuráveis, opções plan/apply, aprovações e fontes Flux | Pod spec de runner, remediação e fluxo PR/MR configuráveis |
| Automação existente | Adapte lógica ao Argo e contrato; preserve state e valide transferência de controle | Adote IaC existente pelo modelo de reconciliação GitOps | Configure repositórios/layers e automação de runners |
| Trade-off | Exige manter Argo e pipeline confiável compatível com contrato | Boa opção para adoção do modelo Flux e lifecycle de runners | Boa opção para operações Terraform orientadas a repositório e PR |

Todos oferecem customização e capacidades relacionadas a drift. Não é benchmark, matriz exaustiva nem afirmação de que alternativas não possam implementar integrações equivalentes. No IaC Stack Controller, engines validados são Terraform/OpenTofu com Argo; outras integrações ainda não são suportadas.

## Por que controlar o próprio workflow?

Uma empresa pode já usar registries privados, state S3, autenticação customizada, análise de segurança, OPA, aprovação via ticket e relatórios de custo. Adapte os steps necessários para um WorkflowTemplate confiável, cadastre um alias e selecione-o na API IaCStack. A equipe de plataforma mantém responsabilidade por identidade, locking, validação, integridade do plano e mudanças na infraestrutura. O controller coordena lifecycle e status sem impor uma pipeline empresarial.

Escolha o modelo adequado à sua plataforma. O IaC Stack Controller está em fase pré-1.0. Use o [guia de instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) para um piloto; há também um [quickstart local]({{< relref "/docs/getting-started/quickstart" >}}). Consulte as [notas da release](https://github.com/iacstack/iac-stack-controller/releases/latest) para ver a qualificação da versão e valide os requisitos do seu ambiente.

Referências: [Tofu Controller](https://flux-iac.github.io/tofu-controller/), [customização de runner](https://flux-iac.github.io/tofu-controller/use-tf-controller/provision-resources-with-customized-runner-pods/), [Burrito](https://docs.burrito.tf/latest/getting-started/), [customização de runner Burrito](https://docs.burrito.tf/v0.12.0/user-guide/override-runner/), [fluxo PR/MR Burrito](https://docs.burrito.tf/latest/guides/pr-mr-workflow/).

[Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}})

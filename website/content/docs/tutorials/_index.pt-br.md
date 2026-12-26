---
title: Guias de integração e customização
linkTitle: Guias
description: Integre Git, adapte workflows e use seu próprio runner.
weight: 30
aliases: ["/docs/tutorials/consumer-examples/", "/docs/tutorials/checkov-security-review/", "/docs/tutorials/infracost-review/"]
---

Use estes guias depois de rodar uma stack, quando quiser adaptar o workflow às ferramentas e aos controles do time. Se ainda não rodou uma, use primeiro o [quickstart com aprovação manual]({{< relref "/docs/getting-started" >}}). Os guias usam um cluster Kubernetes compatível, com os workflows, identidades e acessos necessários; um ambiente de exemplo descartável é opcional.

**Depois de verificar a primeira stack Manual da série 0.8**

- [Detecte drift e decida se deve corrigi-lo]({{< relref "/docs/tutorials/manual-drift" >}}).
- [Envie uma RunRequest individual e confira o resultado]({{< relref "/docs/tutorials/manual-run-request" >}}).

**[Explore os padrões de uso]({{< relref "/docs/tutorials/usage-patterns" >}}).** Escolha uma ideia para o seu cenário antes de ir para um passo a passo.

**Comece por [criar e registrar seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}).**

[Configure RBAC e workload identity]({{< relref "/docs/operations/rbac-identity" >}}) para seus workflows.

[Avalie a adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}}): custo operacional, escopo por cluster, recuperação e credenciais.

## Traga Terraform ou OpenTofu

- [Traga seu workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}): preserve seus módulos, backend e scripts; adapte as etapas ao template registrado no Argo.
- [Migre do GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) ou [monte uma pipeline com várias etapas]({{< relref "/docs/tutorials/build-pipeline" >}}) e [passe o plano entre pods]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

## Traga Ansible

Siga [Execute um playbook Ansible]({{< relref "/docs/tutorials/ansible" >}}) e use o [guia de runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) para incluir suas ferramentas e siga o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}). Um workflow registrado pode rodar seu playbook. Uma receita ponta a ponta de Ansible para esta release e a configuração de EC2 via SSM estão no plano, não são cobertas por este guia.

## Traga scripts shell ou uma CLI

Siga [Execute scripts e CLIs de Day 2]({{< relref "/docs/tutorials/day2-scripts" >}}). [Crie um runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) e use a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}) para devolver resultados. Traga as ferramentas e permissões de que o job precisa; os runners oficiais de Terraform e OpenTofu não incluem a AWS CLI. Uma receita de Day 2 com AWS CLI e Bash está no plano.

- [Agende ou solicite uma reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): configure checagens periódicas ou solicite execução pela API do Kubernetes.
- [Execute Day 2 sob demanda]({{< relref "/docs/tutorials/ondemand-day2" >}}): cadastre uma vez, peça install/verify e consulte o resultado local (v0.5.0).

- [Inspecione drift agendado]({{< relref "/docs/tutorials/drift-inspection" >}}): exercício de diagnóstico e limites de v0.6.0.
- [Inspecione uma RunRequest por evento]({{< relref "/docs/tutorials/event-run-inspection" >}}): pedido individual e acompanhamento do workflow.

## Conecte GitOps e governança

- [Sincronize uma stack do Git com o Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}). O sync entrega a declaração; não substitui a aprovação em um workflow que a exige.
- [Entenda os modos de aprovação]({{< relref "/docs/operations/approval" >}}) ou [personalize a experiência de revisão no Argo]({{< relref "/docs/argo-customization" >}}).
- [Configure aprovação gerenciada pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it) (em inglês) quando o workflow estiver preparado explicitamente para ela.

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

## Observe a frota

[Importe o dashboard Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}) para acompanhar saúde, esperas, drift e política com o coletor da sua plataforma.

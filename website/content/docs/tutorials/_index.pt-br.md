---
title: Guias de integração e customização
linkTitle: Guias
description: Integre Git, adapte workflows e use seu próprio runner.
weight: 30
aliases: ["/docs/tutorials/consumer-examples/", "/docs/tutorials/checkov-security-review/", "/docs/tutorials/infracost-review/"]
---

Escolha uma tarefa que seu time já executa. Se estiver começando, [rode uma stack local]({{< relref "/docs/getting-started/quickstart" >}}) ou [gere um workflow de Argo ou Tekton sem cluster]({{< relref "/docs/getting-started/generate" >}}).

**Depois do Quickstart Kind**

- [Detecte drift e decida se deve corrigi-lo]({{< relref "/docs/getting-started/quickstart" >}}#verified).
- [Envie uma RunRequest individual e confira o resultado]({{< relref "/docs/reference/run-requests" >}}).

**[Explore os padrões de uso]({{< relref "/docs/tutorials/usage-patterns" >}}).** Escolha uma ideia para o seu cenário antes de ir para um passo a passo.

**Comece por [criar e registrar seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}).**

[Configure RBAC e workload identity]({{< relref "/docs/operations/rbac-identity" >}}) para seus workflows.

[Avalie a adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}}): custo operacional, escopo por cluster, recuperação e credenciais.

## Use Terraform ou OpenTofu {#traga-terraform-ou-opentofu}

- [Integre um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}). Mantenha seu módulo e backend. Conecte as entradas e os resultados ao contrato de execução.
- [Migre do GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) ou [monte uma pipeline com várias etapas]({{< relref "/docs/tutorials/build-pipeline" >}}) e [passe o plano entre pods]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

## Execute playbooks Ansible {#traga-ansible}

No [Quickstart Kind com Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}), publique a página do NGINX com Argo ou Tekton e corrija uma alteração manual. Para [usar um playbook existente]({{< relref "/docs/tutorials/ansible" >}}), adapte o [runner]({{< relref "/docs/tutorials/custom-runner" >}}) às suas ferramentas e siga o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}).

## Integre scripts de shell ou uma CLI {#traga-scripts-shell-ou-uma-cli}

Siga [Execute scripts e CLIs de Day 2]({{< relref "/docs/tutorials/day2-scripts" >}}). [Crie um runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) e use a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}) para devolver resultados. Forneça as ferramentas e permissões necessárias para a execução. Os runners de referência de Terraform e OpenTofu não incluem a AWS CLI.

- [Agende ou solicite uma reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): configure checagens periódicas ou solicite execução pela API do Kubernetes.
- [Execute Day 2 sob demanda]({{< relref "/docs/tutorials/ondemand-day2" >}}): cadastre uma vez, peça install/verify e consulte o resultado local.

- [Inspecione drift agendado]({{< relref "/docs/tutorials/drift-inspection" >}}): exercício de diagnóstico.
- [Inspecione uma RunRequest por evento]({{< relref "/docs/tutorials/event-run-inspection" >}}): pedido individual e acompanhamento do workflow.

## Conecte GitOps e governança

- [Sincronize uma stack do Git com o Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}). O sync entrega a declaração; não substitui a aprovação em um workflow que a exige.
- [Entenda os modos de aprovação]({{< relref "/docs/operations/approval" >}}) ou [personalize a experiência de revisão no Argo]({{< relref "/docs/argo-customization" >}}).
- [Configure aprovação gerenciada pelo terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it) (em inglês) quando o workflow estiver preparado explicitamente para ela.

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

## Observe a frota

[Importe o dashboard Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}) para acompanhar saúde, esperas, drift e política com o coletor da sua plataforma.

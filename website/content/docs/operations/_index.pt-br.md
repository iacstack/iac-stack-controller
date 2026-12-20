---
title: Operação
weight: 40
---

Use esta seção para inspecionar uma execução, investigar uma falha ou integrar a telemetria do controller à sua plataforma.

- [Diagnóstico de uma stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) usa `kubectl iacstack status` sem acesso de leitura ao Argo.
- [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) segue uma stack da configuração e do status até o Workflow, os Pods e os logs.
- [UI do Argo Workflows]({{< relref "/docs/operations/argo-ui" >}}) mostra como acessar o Argo, ler o grafo e consultar o que a pipeline publicou para revisão.
- [Observabilidade]({{< relref "/docs/operations/observability" >}}) explica as métricas, os logs, os eventos e como coletá-los.
- [Atualização e desinstalação com Helm]({{< relref "/docs/operations/helm-lifecycle" >}}) explica o ciclo de vida da release e do CRD.
- [Segurança das releases]({{< relref "/docs/operations/release-security" >}}) explica os scans, gates e exceções upstream.
- [Suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}) fornece um ambiente descartável com workflows de exemplo.

- [Aprovação gerenciada via terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) descreve o modo opcional, os artefatos e as permissões necessárias.

{{< alpha-guide "operations/terminal-approval" >}}

## Ciclo de vida e state

Use suspensão para pausar novas reconciliações. `Retain` preserva os recursos na exclusão da stack. `Destroy` solicita teardown ao workflow. Faça backup do state, valide o alvo e revise o plano de destruição antes de aprovar. Se outro processo controla o backend, conclua a transferência antes de habilitar escritas.

Antes de mudar aliases, templates, ServiceAccounts ou configuração do protocolo, drene as tentativas ativas. Preserve o CRD e os CRs ao reverter o deployment. Nos workflows sem autorização, acompanhe a tentativa até o fim antes de recuperar uma execução ausente.

[Arquitetura]({{< relref "/docs/architecture" >}}) · [API da IaCStack]({{< relref "/docs/reference/iacstack-api" >}})

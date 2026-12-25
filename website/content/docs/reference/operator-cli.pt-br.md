---
title: CLI do operador
description: Acompanhe stacks, revise planos e consulte logs pelo kubectl.
weight: 24
---

A CLI do operador usa o contexto Kubernetes autorizado. Ela é distinta da [CLI interna do runner]({{< relref "/docs/reference/execution-cli" >}}).

## Instalação e pré-requisitos

No Linux ou WSL x86-64, use Docker para [extrair a CLI do runner v0.6.0]({{< relref "/docs/eks-labs" >}}#cli). Execute apenas o bloco de instalação do plugin. Ele dispensa credenciais AWS. A [compilação local]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) é uma alternativa. Mantenha `kubectl-iacstack` e `iacstack` no `PATH`.

## Acompanhe uma stack

Substitua o nome e namespace pelos do seu ambiente.

```bash
kubectl iacstack --help
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
```

## Referência de comandos

| Comando | Finalidade |
| --- | --- |
| list | Listar stacks; aceita -A, -l SELECTOR, --state STATE e -o json. |
| status STACK | Consultar status; aceita -o json. |
| steps STACK | Listar nós da execução atual. |
| logs STACK | Consultar logs com --step STEP ou --node ID; --container NAME é opcional. |
| artifacts STACK | Listar saídas; selecionar --step STEP ou --node ID e --artifact NAME. |
| plan STACK | Recuperar o artefato exato da aprovação pendente. |
| approve STACK | Aprovar com --plan-id ID e campos --field KEY=VALUE quando exigidos. |
| reject STACK | Rejeitar com --plan-id ID e campos exigidos. |

Use o nome exato retornado por steps. O container padrão é main. A consulta de logs refere-se à execução atual; preserve o workflow anterior para diagnóstico.

## Aprovação e segurança

A aprovação exige um workflow com gate gerenciado, acesso ao artefato e permissões adequadas. Não confunda aprovação com claim técnico. Não altere diretamente o status do Argo para aprovar. A recuperação de artefatos pode exigir IACSTACK_ARGO_URL (HTTPS confiável) e IACSTACK_ARGO_TOKEN. Consulte [aprovação]({{< relref "/docs/operations/approval" >}}) e [RBAC]({{< relref "/docs/operations/rbac-identity" >}}).

A sintaxe acima corresponde ao help observado no laboratório EKS v0.6.0; consulte o help da sua versão para comandos adicionais.

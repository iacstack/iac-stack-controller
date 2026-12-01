---
title: Operação
weight: 45
---

## Inspecione uma stack

```bash
kubectl -n platform-system get iacstack
kubectl -n platform-system describe iacstack STACK
kubectl -n platform-system get iacstack STACK -o json | jq '.status'
kubectl -n platform-system logs deployment/iacstack-controller --tail=100
```

Use a identificação do workflow no status da stack para encontrar a tentativa no Argo. Correlacione a condição da stack, os nós do workflow e os logs durante a investigação.

| Sinal | O que conferir |
| --- | --- |
| Aguardando aprovação | Encontre o nó de suspensão e o plano daquele workflow. |
| `Blocked` | Inspecione o resultado e a razão registrada pela política ou aprovação. |
| Workflow ausente | Confira alias, namespace do template e RBAC do controller. Se a execução estiver registrada como perdida, investigue Pods, backend e lock do state antes de recuperar. |
| Drift | Confira o gatilho, o plano e a política. Verifique se o alvo volta ao estado declarado após correção automática ou aprovação. |

## Ciclo de vida e state

Use suspensão para pausar novas reconciliações. `Retain` preserva os recursos na exclusão da stack. `Destroy` solicita teardown ao workflow. Faça backup do state, valide o alvo e revise o plano de destruição antes de aprovar. Se outro processo controla o backend, conclua a transferência antes de habilitar escritas.

Antes de mudar aliases, templates, ServiceAccounts ou configuração do protocolo, drene as tentativas ativas. Preserve o CRD e os CRs ao reverter o deployment. Nos workflows sem autorização, acompanhe a tentativa até o fim antes de recuperar uma execução ausente.

[Arquitetura]({{< relref "/docs/architecture" >}}) · [API da IaCStack]({{< relref "/docs/reference/iacstack-api" >}})

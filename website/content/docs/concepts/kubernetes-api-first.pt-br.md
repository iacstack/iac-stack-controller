---
title: Kubernetes API-first
description: Por que um recurso persistente da API muda o ciclo de vida de infraestrutura.
weight: 10
---

Um job CI convencional solicita executar comandos agora. Uma `IaCStack` é uma declaração persistente de intenção. O operador reconcilia o recurso; a CRD define seu schema e Kubernetes guarda spec e status. O controller não é engine IaC nem backend de state.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: app-compute
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/your-org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: governed
  inputs:
    instance_count: "3"
  reconciliation:
    driftCheckInterval: 24h
  lifecycle:
    deletionPolicy: Retain
```

Exemplo ilustrativo: registre o alias e forneça repositório, revisão e inputs reais.

| Conceito da API | Comportamento |
| --- | --- |
| Estado desejado | Fonte, inputs, workflow e lifecycle na spec |
| Estado observado | Status e conditions registram tentativas e resultados |
| Reconciliação | Nova intenção, retries elegíveis e checagens de drift |
| Dependências | Controlam elegibilidade e suspensão |
| Exclusão | Retain por padrão; Destroy solicita teardown governado |

Agente GitOps, cliente autorizado de API ou portal podem submeter a mesma declaração. RBAC Kubernetes controla acesso ao recurso, não privilégios de nuvem ou propriedade do backend. Workflow controla fonte, locking, credenciais, plan, política, apply e verificação. Controller garante uma tentativa ativa por stack, não um escritor por backend entre stacks. Agendar drift não implica correção automática.

[Integração com Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}}) · [Primeiros passos]({{< relref "/docs/getting-started" >}})

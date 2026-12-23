---
title: Área de trabalho e artefatos
description: Transporte planos entre Pods isolados de workflow.
weight: 90
---

Um novo Pod Argo não herda arquivos nem ambiente do anterior. O controller transporta sinais pequenos, não planos, state ou workspaces.

| Transporte | Uso |
| --- | --- |
| emptyDir | Containers do mesmo Pod apenas |
| PVC por workflow | Steps sequenciais nos mesmos caminhos; exige storage dinâmico |
| Repositório privado de artefatos Argo | Transporte entre Pods e evidências retidas; configure repository e identidade |
| Storage externo existente | Workflow controla download, verificação e acesso |

O [template de pipeline do exemplo]({{< site-asset "examples/consumer/workflow.yaml" >}}) usa PVC em /workspace e volumeClaimGC. State IaC continua no backend Kubernetes. Em ambientes que usam storage de objetos, configure um repositório privado de artefatos no Argo separado do backend de state IaC. Escolha um driver compatível com seu ambiente; evite compartilhamento de workspace gravável entre execuções independentes. Veja [RBAC e acesso a artefatos]({{< relref "/docs/operations/rbac-identity" >}}).

```yaml
volumeClaimTemplates:
  - metadata:
      name: workspace
    spec:
      accessModes: [ReadWriteOnce]
      resources:
        requests:
          storage: 1Gi
```

Com repositório privado de artefatos suportado pelo Argo já configurado, declare output e input artifact correspondente:

```yaml
# Plan template
outputs:
  artifacts:
    - name: saved-plan
      path: /workspace/change.plan
# Subsequent steps task passes:
# arguments.artifacts[0].name: saved-plan
# arguments.artifacts[0].from: "{{steps.plan.outputs.artifacts.saved-plan}}"
```

Template consumidor declara input artifact com mesmo nome e caminho desejado. O [fixture governado de desenvolvimento](https://github.com/iacstack/iac-stack-controller/tree/main/tests/e2e/fixtures/governed) demonstra transporte completo de workspace por artifacts.

Preserve plano binário revisado, revisão, lock file de providers, binding, inputs e engine. Confira integridade de plano/workspace e revalide alvo/state antes de mutar. Não refaça plan e aplique silenciosamente após aprovação. Locking de backend continua necessário. Restrinja acesso, criptografe artifacts, limite chaves/retenção e limpe workspaces temporários. Planos podem conter dados sensíveis; não publique em status, parâmetros ou logs públicos. Controller não provisiona storage nem artifact repository.

[Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Referência da CLI]({{< relref "/docs/reference/execution-cli" >}})

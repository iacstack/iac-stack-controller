---
title: Migre uma pipeline GitHub Actions
description: Transporte pipeline de plan/apply preservando state.
weight: 85
---

YAML GitHub Actions não é importado diretamente. Preserve infraestrutura, módulos, state e scripts reutilizáveis; adapte orquestração e identidade.

## Antes e depois

```yaml
# Existing GitHub Actions plan job fragment
jobs:
  plan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
      - run: terraform init -input=false
      - run: terraform validate
      - run: terraform plan -input=false -out=change.plan
```

| Mecanismo existente | Equivalente Argo |
| --- | --- |
| checkout/ref | Intent validada e revisão imutável |
| setup-terraform | Runner fixado ou imagem própria com CLI |
| jobs/needs | Steps ou DAG |
| upload-artifact | PVC ou artifact repository |
| aprovação de environment | Suspend/política Argo e autorização separada do controller |
| Role OIDC | Workload identity do cluster |
| exit do job | Status Argo mais resultado funcional |

```yaml
# Argo template fragment
script:
  image: ghcr.io/iacstack/iacstack-runner-terraform:v0.1.0-alpha.1
  command: [bash]
  env:
    - {name: INTENT, value: "{{workflow.parameters.intent}}"}
    - {name: WORKFLOW, value: "{{workflow.name}}"}
  source: |
    set -euo pipefail
    iacstack intent get sourceRef.repository
    # Resolve validated source and target, run existing plan script.
    # Publish resolved-source and functional result via CLI.
```

São trechos, não workflows completos executáveis. Para pipeline completa concreta, use [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}}) e manifesto para download. Adapte fonte, backend, inputs e identidade. Preserve plano salvo com [workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}); integre CLI usando [runners personalizados]({{< relref "/docs/tutorials/custom-runner" >}}). Revisão plan-only não pode reportar Verified para mudanças não aplicadas.

## Transição
Teste em state isolado. Registre IDs de recursos, faça backup, confira chave de backend, identidade e versões engine/providers. Interrompa escritores anteriores, revise primeiro plan real sem mutação e investigue diferenças inesperadas. Só então habilite apply governado. Rollback exige drenar tentativas e parar novo escritor antes de restaurar antigo.

[Checklist completo de adoção]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Referência da CLI]({{< relref "/docs/reference/execution-cli" >}})

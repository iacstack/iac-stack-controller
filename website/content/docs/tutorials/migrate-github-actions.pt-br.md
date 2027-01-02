---
title: Migre uma pipeline GitHub Actions
description: Transporte pipeline de plan/apply preservando state.
weight: 85
---

Ao migrar, preserve a infraestrutura, os módulos, o state e os scripts reutilizáveis. Adapte a orquestração e a identidade ao motor escolhido. O exemplo abaixo usa Argo.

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

### Execute o script do repositório

Extraia os comandos de plano do job para `plan.sh`. Faça checkout de uma revisão confiável da automação no workspace e monte esse diretório em `/opt/automation`. O trecho abaixo representa o container da etapa de plano no Argo. Use a imagem de referência ou [uma imagem própria]({{< relref "/docs/tutorials/custom-runner" >}}).

```yaml
container:
  image: ghcr.io/iacstack/iacstack-runner-terraform:v0.9.2
  command: [bash]
  args: [/opt/automation/plan.sh]
  env:
    - {name: INTENT, value: "{{workflow.parameters.intent}}"}
    - {name: WORKFLOW, value: "{{workflow.name}}"}
    - {name: IACSTACK_WORKFLOW_UID, value: "{{workflow.uid}}"}
  volumeMounts:
    - {name: automation, mountPath: /opt/automation, readOnly: true}
    - {name: workspace, mountPath: /workspace}
```

O volume `automation` contém a lógica da pipeline. `spec.sourceRef` escolhe o módulo Terraform. Valide essa origem, resolva o commit e guarde o plano em `/workspace`. A etapa de apply precisa do [mesmo plano salvo]({{< relref "/docs/tutorials/workspace-artifacts" >}}), do mesmo destino e de autorização. Use `Verified` somente depois de aplicar a mudança e conferir o resultado.

Veja [workflows completos em Argo e Tekton]({{< relref "/docs/reference/workflows" >}}) com checkout, RBAC e scripts separados.

## Transição
Teste em state isolado. Registre IDs de recursos, faça backup, confira chave de backend, identidade e versões engine/providers. Interrompa escritores anteriores, revise primeiro plan real sem mutação e investigue diferenças inesperadas. Só então habilite apply governado. Rollback exige drenar tentativas e parar novo escritor antes de restaurar antigo.

[Checklist completo de adoção]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Referência da CLI]({{< relref "/docs/reference/execution-cli" >}})

---
title: Gerar e revisar um workflow
description: Teste a geração com o plugin v0.8.5 sem acesso a um cluster.
weight: 9
---

Instale o [plugin v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e abra uma pasta vazia em um repositório de trabalho. Estes exemplos são locais. O primeiro usa um PVC com OpenTofu. O segundo usa um nome fictício de bucket para o backend do Terraform.

## Argo Workflows

```bash
kubectl iacstack generate workflow --engine argo --tool opentofu \
  --preset manual-approval --name demo-argo --backend pvc \
  --storage-class standard --output demo-argo
kubectl iacstack contract validate demo-argo/workflow.yaml
kubectl iacstack contract test demo-argo/workflow.yaml
```

## Tekton Pipelines

```bash
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --preset manual-approval --name demo-tekton --backend s3 \
  --region us-east-1 --bucket iacstack-example-state --output demo-tekton
kubectl iacstack contract validate demo-tekton/workflow.yaml
kubectl iacstack contract test demo-tekton/workflow.yaml --case C09
```

## Confira o resultado

Espere `StaticProfileValid` na validação. O teste do Argo retorna `SyntheticEnvelopeAccepted`. O caso C09 do Tekton retorna `SyntheticPlanObserved`. Confira o YAML, a origem dos scripts, as imagens e `generation.lock.yaml` antes de fazer o commit.

```bash
git add -- demo-argo demo-tekton
git diff --cached -- demo-argo demo-tekton
```

Depois da revisão, registre apenas os arquivos de exemplo.

```bash
git commit -m "Review native workflow examples" -- demo-argo demo-tekton
```

A geração e os testes de contrato não criam recursos. Para executar de verdade, volte aos [Quickstarts]({{< relref "/docs/getting-started" >}}). Mantenha o template do guia Argo ou gere uma Pipeline com o kit do guia Tekton. Cada guia exige a identidade, o módulo, o backend e o perfil correspondentes. Não sincronize os exemplos gerados neste exercício com o cluster.

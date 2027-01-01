---
title: Gerar e revisar um workflow
description: Teste a geração com o plugin v0.9.1 sem acesso a um cluster.
weight: 9
---

Instale o [plugin v0.9.1]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) e abra uma pasta vazia em um repositório de trabalho. Estes exemplos são locais. O primeiro usa um PVC com OpenTofu. O segundo usa um nome fictício de bucket para o backend do Terraform.

Na v0.9.1, a CLI ainda gera `examples/stack.example.yaml` em alpha. Para uma Stack nova, copie esse arquivo para fora do diretório gerado e ajuste apenas `apiVersion` para `iacstack.io/v1beta1`. [Valide a cópia com a CLI 0.9.1]({{< relref "/docs/reference/iacstack-api#beta" >}}).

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

Os [Quickstarts]({{< relref "/docs/getting-started" >}}) fornecem o WorkflowTemplate ou a Pipeline completos. Mantenha os arquivos gerados neste exercício fora do cluster. A validação offline não executa o runner nem verifica acesso ao destino.

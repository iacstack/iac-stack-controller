---
title: Generate and review a workflow
description: Test the v0.9.1 plugin without a cluster.
weight: 9
---

Install the [v0.9.1 plugin]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) and open an empty directory inside a working Git repository. These examples run locally. The first uses a PVC with OpenTofu. The second uses a placeholder bucket for Terraform state.

The v0.9.1 CLI still generates `examples/stack.example.yaml` in alpha. For a new Stack, copy this file outside the generated directory and set only `apiVersion` to `iacstack.io/v1beta1`. [Validate the copy with CLI 0.9.1]({{< relref "/docs/reference/iacstack-api#beta" >}}).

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

## Check the result

Expect `StaticProfileValid` during validation. The Argo contract test returns `SyntheticEnvelopeAccepted`. Tekton case C09 returns `SyntheticPlanObserved`. Review the YAML, script source, image references and `generation.lock.yaml` before committing.

```bash
git add -- demo-argo demo-tekton
git diff --cached -- demo-argo demo-tekton
```

After review, commit only the example directories.

```bash
git commit -m "Review native workflow examples" -- demo-argo demo-tekton
```

The [Quickstarts]({{< relref "/docs/getting-started" >}}) provide complete WorkflowTemplate or Pipeline files. Keep generated exercise files out of the cluster. Offline validation does not run the image or check target access.

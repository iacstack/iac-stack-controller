---
title: "Create your own workflow"
description: "Argo Workflows · Tekton Pipelines"
weight: 65
---

Start with a copy of the [Kind example]({{< relref "/docs/getting-started/quickstart" >}}). Choose your project, runner, plugins and step order. Keep the inputs, results and authorization guarantees implemented by your workflow consistent with its profile.

## 1. Download a reference in an empty directory

Choose your engine. This exercise runs locally.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/values.yaml -o values.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml -o resources.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/workflow.yaml -o workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/values.yaml -o values.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/resources.yaml -o resources.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/workflow.yaml -o workflow.yaml
```

{{< engine-part "end" >}}

## 2. Customize the implementation

1. **`resources.yaml`**. Separate claim creation, engine results and target access. The Kind target Role covers NGINX and Echo objects. Add the necessary verbs for additional resource types.
2. **`workflow.yaml`**. Pick a new name and keep the platform checkout at a fixed revision outside the module directory. Store validation, plan, policy and apply commands in versioned files. The YAML defines order, volumes, images and step interfaces.
3. **`values.yaml`**. Register a new alias. Point `templateRef.name` or `pipelineRef.name` to the published definition. On Tekton refresh the admitted spec SHA-256 after any change. Preserve other aliases on the installation.

## 3. Validate the contract

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml --mode offline
```

On an isolated cluster, follow the [Quickstart installation order]({{< relref "/docs/getting-started/quickstart" >}}#step-3) with the reviewed files. Choose the new alias in `spec.workflowRef.name` on a test stack. Check identity, revision, approval, result and cleanup. Offline testing does not run the image.

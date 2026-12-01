---
title: Create your own workflow
description: Copy a working workflow, register a second alias and reconcile a separate stack.
weight: 65
---

Finish [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) in your isolated cluster (or start with [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}})). Keep the cluster running. Run the commands in the quickstart directory containing `workflow-release.yaml`, `controller-config.yaml` and `stack.yaml`. Keep `CHART`, `CHART_VERSION` and `APP_VERSION` set as in the quickstart. This lab creates a second stack without changing the first stack's state.

## 1. Create a WorkflowTemplate

Copy the working manifest under a new template name. The lab reuses the existing narrowly scoped ServiceAccount and namespace.

```bash
sed 's/name: iacstack-quickstart-direct/name: my-direct/' workflow-release.yaml > my-workflow.yaml
kubectl apply -f my-workflow.yaml
kubectl -n argo-workflows get workflowtemplate my-direct
```

Open `my-workflow.yaml`. In the direct template, the runner is selected per step:

```yaml
script:
  image: ghcr.io/iacstack/iacstack-runner-opentofu:v0.1.0-alpha.2
  imagePullPolicy: IfNotPresent
  command: [bash]
  env:
    - name: INTENT
      value: "{{workflow.parameters.intent}}"
    - name: WORKFLOW
      value: "{{workflow.name}}"
    - name: IAC_ENGINE
      value: tofu
```

This is a fragment of the existing template, not a standalone manifest. For Terraform use the corresponding runner image and set `IAC_ENGINE: terraform` in the environment value. For a custom image, use [the runner guide]({{< relref "/docs/tutorials/custom-runner" >}}). In a DAG, each task may select its own image.

## 2. Register an additional alias

Save the following complete lab configuration as `custom-values.yaml`. Helm replaces list values, so retain the original alias as well as the new one. Drain active attempts before changing integration settings.

```yaml
controller:
  stackNamespace: platform-system
  workers: 4
  leaderElection: true
defaultWorkflow: direct
workflows:
  - name: direct
    namespace: argo-workflows
    templateRef:
      name: iacstack-quickstart-direct
    serviceAccountName: iacstack-quickstart
    contract:
      authorization: false
    parameters:
      input:
        intent: intent
      output:
        resolvedSource: resolved-source
        result: execution-result
  - name: my-direct
    namespace: argo-workflows
    templateRef:
      name: my-direct
    serviceAccountName: iacstack-quickstart
    contract:
      authorization: false
    parameters:
      input:
        intent: intent
      output:
        resolvedSource: resolved-source
        result: execution-result
```


```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values custom-values.yaml --wait --timeout 4m
```

An alias is not an image name or a workflow execution name. It is the mapping between a stack and a trusted template. Both aliases deliberately disable the authorization handshake for this disposable direct-apply lab. Do not reuse this trust model for arbitrary production mutations.

## 3. Select the alias and execute

Create a new stack name so that the quickstart's backend key and target remain separate.

```bash
sed -e 's/name: hello-stack/name: custom-stack/' \
    -e 's/name: direct/name: my-direct/' stack.yaml > custom-stack.yaml
kubectl apply -f custom-stack.yaml
kubectl -n platform-system get iacstack custom-stack -w
```

Stop the watch when the attempt finishes and inspect the result:

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=custom-stack
kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}'
kubectl -n platform-system describe iacstack custom-stack
```

Expect the message `Hello from IaCStack` and a successful stack condition. Change `spec.inputs.message` to trigger another execution. If it fails, inspect the workflow and Pod events. Follow [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

## 4. Change the pipeline

The full direct template contains source validation, revision resolution, backend setup, plan, apply and verification. Keep these guarantees when extracting commands into your own scripts. Split into steps or a DAG when needed; pass the saved plan and required workspace as protected artifacts or through an appropriate PVC. Use output parameters only for the small contract signals.

To add approval, use a suspend step and the authorization-enabled configuration described in [the execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}) and the [manual approval tutorial]({{< relref "/docs/tutorials/manual-approval" >}}). Do not simply enable authorization on a template that does not publish a request and claim a grant.

Next: [build a custom runner]({{< relref "/docs/tutorials/custom-runner" >}}), then [bring your own pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}). Delete the cluster only if you created it for the Kind quickstart; otherwise follow the scoped Helm lifecycle guide.

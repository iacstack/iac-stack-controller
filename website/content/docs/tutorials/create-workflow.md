---
title: Create your own workflow
description: Connect an Argo WorkflowTemplate to an IaCStack.
weight: 65
---

This advanced example uses a static alias to select an Argo WorkflowTemplate. See [How it works]({{< relref "/docs/how-it-works" >}}) and the alternative [namespace profile]({{< relref "/docs/getting-started/helm" >}}) in the v0.7 candidate.

## 1. Clone a working WorkflowTemplate

This example requires an isolated cluster with the controller, Argo Workflows and the legacy Direct example from `website/static/examples/quickstart` already installed. The Manual quickstart uses a different template. Keep its example directory and chart variables. Confirm the selected context and adapt names/namespaces if your installation differs. Save a copy of the installed template without changing the original:

```bash
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct -o yaml > my-workflow.yaml
```

Open `my-workflow.yaml` in your editor. Under `metadata`, keep only `name: my-direct` and `namespace: argo-workflows`. Remove `status` if present. Keep the complete `spec`, including the runner you installed, the ServiceAccount and the script. The excerpt below is a reading aid, not a replacement for the file.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: my-direct
  namespace: argo-workflows
spec:
  entrypoint: direct
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
  templates:
    - name: direct
      volumes:
        - name: lab-scripts
          configMap:
            name: iacstack-lab-direct-script
      container:
        image: ghcr.io/iacstack/iacstack-runner-opentofu:v0.5.0
        command: [bash]
        args: ["/lab/scripts/validate-plan-apply.sh"]
        env:
          - {name: INTENT, value: "{{workflow.parameters.intent}}"}
          - {name: WORKFLOW, value: "{{workflow.name}}"}
          - {name: IAC_ENGINE, value: tofu}
        volumeMounts:
          - {name: lab-scripts, mountPath: /lab/scripts, readOnly: true}
      outputs:
        parameters:
          - name: execution-binding
            globalName: execution-binding
            valueFrom: {path: /tmp/resolved-source, default: ""}
          - name: execution-result
            globalName: execution-result
            valueFrom: {path: /tmp/execution-result, default: ""}
```

**Your choices:** template and step names, order, runner image and commands. **Keep the contract:** accept the mapped `intent` parameter. The runner uses `iacstack intent read`, then publishes the mapped `execution-binding` and `execution-result` outputs. If you rename those parameters, change both the workflow and its alias mapping. See the [execution contract]({{< relref "/docs/reference/execution-contract" >}}) before enabling authorization or replacing the runner implementation.

Validate the YAML against the cluster. If validation passes, apply it and check the template name:

```bash
kubectl apply --dry-run=server -f my-workflow.yaml
```

```bash
kubectl apply -f my-workflow.yaml
kubectl -n argo-workflows get workflowtemplate my-direct
```

## 2. Register the alias

Run `helm get values iacstack-controller -n platform-system -o yaml > custom-values.yaml`. Append the item below to the existing `workflows` list; keep the other aliases. Apply when no workflow attempts are active.

```yaml
  - name: my-direct
    namespace: argo-workflows
    templateRef: {name: my-direct}
    serviceAccountName: iacstack-quickstart
    contract: {authorization: false}
    parameters:
      input: {intent: intent}
      output: {executionBinding: execution-binding, executionResult: execution-result}
```

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  -n platform-system -f custom-values.yaml --wait
```

Authorization is disabled only for this isolated, direct-apply example. Keep the ServiceAccount scoped to the lab.

## 3. Use the alias from an IaCStack

Save the following as `custom-stack.yaml` for a separate ConfigMap and state. In the manifest, `spec.workflowRef.name` selects `my-direct`, `sourceRef` still identifies the IaC module, and `spec.inputs.message` carries the new value.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: custom-stack
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: main
  workflowRef:
    name: my-direct
  inputs:
    message: Hello from custom workflow
  lifecycle:
    deletionPolicy: Retain
```

```bash
kubectl apply -f custom-stack.yaml
kubectl -n platform-system get iacstack custom-stack -w
```

**Inspect the result the workflow returned.** First read the run name from the stack:

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack custom-stack -o jsonpath='{.status.execution.workflow}')
```

Then inspect the Argo outputs. The controller reads `execution-result` and updates the stack status.

```bash
kubectl -n argo-workflows get workflow "$WORKFLOW" -o jsonpath='{.status.outputs.parameters}'
```

After reconciliation, confirm the ConfigMap: `kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}'`. Expect `Hello from custom workflow`. Keep `my-workflow.yaml` if you want to [try your own runner]({{< relref "/docs/tutorials/custom-runner" >}}) next.

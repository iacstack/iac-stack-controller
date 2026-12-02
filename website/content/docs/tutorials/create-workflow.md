---
title: Create your own workflow
description: Clone the Kind workflow and add an input validation step without rebuilding the runner.
weight: 65
---

Complete the direct apply in the [Kind quickstart]({{< relref "/docs/getting-started/quickstart" >}}). Keep the cluster running and use the same `quickstart` directory and shell variables: `CHART`, `CHART_VERSION` and `APP_VERSION`. You'll also need `jq`. This exercise uses the installed quickstart WorkflowTemplate and its official release runner. It does not change the original workflow, ConfigMap, state or image.

## 1. Add a validation step

Download the [message validator]({{< site-asset "examples/custom-workflow/validate-message.sh" >}}) and the [template cloning helper]({{< site-asset "examples/custom-workflow/clone-with-validation.sh" >}}):

```bash
curl -fsSL "{{< site-asset "examples/custom-workflow/validate-message.sh" "absolute" >}}" -o validate-message.sh
curl -fsSL "{{< site-asset "examples/custom-workflow/clone-with-validation.sh" "absolute" >}}" -o clone-with-validation.sh
```

Open `validate-message.sh` and change `max_length=80` to `max_length=32`. The script reads `inputs.message` from the execution intent, rejects a blank or oversized message, and logs the new limit without printing the input. A nonzero exit fails the step before OpenTofu or Terraform runs.

Generate and inspect the clone:

```bash
kubectl config current-context
bash clone-with-validation.sh "$APP_VERSION" > my-workflow.yaml
cat my-workflow.yaml
kubectl apply --dry-run=server -f my-workflow.yaml && kubectl apply -f my-workflow.yaml
```

In `my-workflow.yaml`, `spec.entrypoint` now points to `custom`. The first step, `validate-message`, runs your Bash script. The second, `execute`, calls the original template. The clone keeps the original ServiceAccount and both steps use the same versioned runner. The source template in the cluster is unchanged.

| Want to change… | Edit… |
| --- | --- |
| The work the user requests | `spec.inputs.message` in the IaCStack. |
| The content checked before execution | `validate-message.sh`; regenerate and apply `my-workflow.yaml` for new runs. |
| Step order, image or commands | The new WorkflowTemplate's `steps` and each step's `container`. Keep the runner version explicit. |
| How the controller and workflow exchange data | The alias mapping and the [execution contract]({{< relref "/docs/reference/execution-contract" >}}). This exercise keeps `intent`, `resolved-source` and `execution-result` unchanged. |

The validator gets the same `INTENT` and `WORKFLOW` environment values as the original node. `iacstack intent get inputs.message` reads the controller request; it does not read the Kubernetes object directly. Only the execution node resolves the source revision and backend binding, applies the saved plan, verifies the result and publishes `resolved-source` and `execution-result` for the controller.

## 2. Register the new template

Drain any active attempts before upgrading Helm values. The following adds `my-direct` without removing the `direct` alias or other lab aliases already installed. Helm replaces list values, so start with the active configuration rather than applying a file with only the new alias.

```bash
helm get values iacstack-controller -n platform-system -o json |
  jq -e '
    if any(.workflows[]; .name == "direct") then
      .workflows |= (map(select(.name != "my-direct")) + [{
        name: "my-direct",
        namespace: "argo-workflows",
        templateRef: {name: "my-direct"},
        serviceAccountName: "iacstack-quickstart",
        contract: {authorization: false},
        parameters: {
          input: {intent: "intent"},
          output: {resolvedSource: "resolved-source", result: "execution-result"}
        }
      }])
    else error("the quickstart direct alias is missing")
    end
  ' > custom-values.yaml &&
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values custom-values.yaml --wait --timeout 4m
```

The alias selects a trusted template; it is not an image tag or Workflow instance name. This disposable lab keeps technical authorization disabled, just like the direct quickstart. Do not copy that setting into an arbitrary production workflow.

## 3. Run it with a valid message

Use a new stack name to keep the backend key and ConfigMap separate from the first lab.

```bash
sed -e 's/name: hello-stack/name: custom-stack/' \
    -e 's/name: direct/name: my-direct/' \
    -e 's/^    message:.*/    message: Hello from custom workflow/' \
    stack.yaml > custom-stack.yaml
kubectl apply -f custom-stack.yaml
kubectl -n platform-system get iacstack custom-stack -w
```

When the attempt finishes, stop the watch with Ctrl+C and check the workflow and target:

```bash
CUSTOM_WORKFLOW=$(kubectl -n platform-system get iacstack custom-stack \
  -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$CUSTOM_WORKFLOW" -o json |
  jq -r '.status.nodes[] | select(.displayName == "validate-message" or .displayName == "execute") |
    [.displayName, .phase, .startedAt, .finishedAt] | @tsv'
kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}{"\n"}'
```

In the [Argo UI]({{< relref "/docs/operations/argo-ui" >}}), open `CUSTOM_WORKFLOW`. The graph shows `validate-message` before `execute`; both should succeed. The validator log should say `Message validation passed (limit: 32).`. The ConfigMap should contain `Hello from custom workflow`.

## 4. Prove that invalid input stops execution

Submit a separate stack with a whitespace-only message. This leaves both working ConfigMaps unchanged.

```bash
sed -e 's/name: custom-stack/name: custom-invalid-stack/' \
    -e 's/^    message:.*/    message: "   "/' custom-stack.yaml > custom-invalid-stack.yaml
kubectl apply -f custom-invalid-stack.yaml
kubectl -n platform-system get iacstack custom-invalid-stack -w
```

Stop the watch after the failure. Open the failed attempt from `status.execution.workflow` in Argo. Expect `validate-message` to fail with `Invalid message`, and `execute` not to run. The following ConfigMap query should return nothing:

```bash
kubectl -n iacstack-quickstart get configmap custom-invalid-stack --ignore-not-found
kubectl -n platform-system delete iacstack custom-invalid-stack --ignore-not-found
```

Keep `my-workflow.yaml` and the working `custom-stack` if you want to [build a custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) next. The next exercise swaps the image, not the execution contract. To integrate an existing pipeline, see [Bring your own pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}). When finished, follow the [Kind cleanup]({{< relref "/docs/getting-started/quickstart" >}}); do not delete clusters you did not create for the lab.

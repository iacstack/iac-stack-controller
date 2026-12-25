---
title: Direct apply on Kind
weight: 20
---

**v0.7.0 preview.** Wait for the tested plugin, chart and runner to be published. Start in a new, isolated lab. The workflows share a stack name and state volume. Never switch templates on an existing stack to try this exercise.

Direct applies any planned change **without human review**, including destruction. Use it only when the workflow and all authorized requests can be trusted to change the lab. For a human decision use the manual quickstart.

The template owns the checkout and checks the revision, state binding and saved plan digest before claiming authorization to apply. A normal empty plan returns `NoChanges`.

## 1. Prepare the lab

Complete only steps 1 and 2 of the [Kind quickstart]({{< relref "/docs/getting-started/quickstart" >}}). Stop before requesting a ServiceAccount. Keep that Bash session open.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
NS=platform-system
STACK=hello-stack
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/a81684c54854cc1a0e35a4d24d3505401b4d302d/website/static/examples/kind-lab
kubectl apply -f "$LAB/direct-pvc.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-direct-pvc
```

## 2. Submit the stack

Expect `workflowRef.name` to select `iacstack-kind-direct-pvc` by its exact name. Stop on a missing template or a permission error.

```bash
kubectl create -f "$LAB/direct-pvc-stack.yaml"
```

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Expect `Verified` and `Hello from Kind false`.

## Clean up

After the run closes, [delete only this Kind cluster]({{< relref "/docs/getting-started/quickstart" >}}#cleanup). Deleting the stack alone leaves the ServiceAccount and state volume.

---
title: Manual approval workflow
weight: 20
---

**Release-based alternative:** [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}) includes manual approval and OPA policy on the quickstart cluster without local image builds. The exercise below uses the development harness.

Review a saved plan before changing the target. This exercise uses the Kind lab's existing `iacstack` alias and selects an input that routes the plan to manual approval. The diagram shows that path.

![Plan review, approval or rejection, and authorization before apply]({{< site-asset "diagrams/workflow-manual.en.svg" >}})

## 1. Submit a plan for review

Keep the cluster from [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}). Download [manual-review.yaml]({{< site-asset "examples/kind/manual-review.yaml" >}}) and apply it.

```bash
kubectl apply -f manual-review.yaml
kubectl -n platform-system get iacstack manual-review -w
```

## 2. Inspect the plan and the running gate

Once the workflow reaches its suspend node, retrieve the plan summary and node ID. In Argo, the plan node also holds the detailed plan review artifact.

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack manual-review \
  -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq '.status.outputs.parameters // [] | map(select(.name == "plan-summary"))'
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq '.status.nodes | to_entries[] | select(.value.type == "Suspend" and .value.phase == "Running") | .key'
```

Check that the target is still absent with `kubectl -n e2e-target get cm manual-review --ignore-not-found`.

[Open the UI and inspect the plan node]({{< relref "/docs/operations/argo-ui" >}})

## 3. Decide and verify

Set the ID of the running node, then choose `Approve` or `Reject`. The CLI command below runs inside the Argo server in this disposable lab.

```bash
NODE_ID="paste-node-id-here"
DECISION=Approve
kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector "id=$NODE_ID,phase=Running" \
  --output-parameter "approval=$DECISION" --phase Succeeded
```


```bash
kubectl -n platform-system get iacstack manual-review -o json | jq '.status'
kubectl -n e2e-target get configmap manual-review --ignore-not-found
```

On approval, the workflow requests and claims the controller grant before applying the reviewed plan. On rejection, the target stays unchanged and the stack reports the decision. To try the other choice, submit a new input and retrieve the new workflow and node ID.

```bash
kubectl -n platform-system patch iacstack manual-review --type=merge \
  -p '{"spec":{"inputs":{"cidr":"10.83.0.0/16"}}}'
```

[Execution contract]({{< relref "/docs/reference/execution-contract" >}}) · [OPA governance workflow]({{< relref "/docs/tutorials/opa-governance" >}})

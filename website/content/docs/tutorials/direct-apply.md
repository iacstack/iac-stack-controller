---
title: Direct apply workflow
weight: 10
---

Change an input on the stack from [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) and watch the same workflow apply the new intent. The `direct` alias uses automatic apply in the lab.

![Direct workflow from validation through verification]({{< site-asset "diagrams/workflow-direct.en.svg" >}})

## 1. Update the message

Check that the current context is the isolated cluster used for the quickstart (in Kind, `kind-iacstack-quickstart`), then update `spec.inputs.message` on the stack.

```bash
kubectl config current-context
kubectl -n platform-system patch iacstack hello-stack --type merge \
  -p '{"spec":{"inputs":{"message":"IaCStack reconciled"}}}'
kubectl -n platform-system get iacstack hello-stack -w
```

## 2. Inspect the new execution

Wait for the new attempt to finish, stop the watch, and check the updated value.

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

Expect `IaCStack reconciled`. To request another plan with the same desired ConfigMap, change an unused input. The quickstart reads only `message` from inputs. This produces a new intent and the engine should return `NoChanges`.

```bash
kubectl -n platform-system patch iacstack hello-stack --type merge \
  -p '{"spec":{"inputs":{"review_run":"second-plan"}}}'
kubectl -n platform-system get iacstack hello-stack -w
```

After the new attempt finishes, check its result and the target.

```bash
kubectl -n platform-system get iacstack hello-stack -o json | jq '.status'
kubectl -n iacstack-quickstart get cm hello-stack -o jsonpath='{.data.message}'
```

## EKS example

The EKS lab used a separate template with a simplified OPA policy set to automatic apply. The plan proposed one security group, the manual gate was skipped and EC2 confirmed creation after the stack reported `Verified`. The image shows the plan before apply.

![Plan review with one security group to create]({{< site-asset "images/tutorials/direct-sg-plan.png" >}})

[Apply with approval]({{< relref "/docs/tutorials/manual-approval" >}}) · [Cleanup and state ownership]({{< relref "/docs/operations/helm-lifecycle" >}})

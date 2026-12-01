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

The ConfigMap should show `IaCStack reconciled`. To try a gate, continue with the [manual approval workflow]({{< relref "/docs/tutorials/manual-approval" >}}), or the [release-based consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}), which reuse this same cluster without local builds.

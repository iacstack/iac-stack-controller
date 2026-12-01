---
title: Direct apply workflow
weight: 10
---

Run an automatic workflow in the disposable Kind cluster from [Get started]({{< relref "/docs/getting-started" >}}). The lab registers it as `iacstack-independent`, with controller authorization disabled. Each attempt resolves the revision and target, plans, applies changes, and verifies the result.

![Direct workflow from validate to verification]({{< site-asset "diagrams/workflow-direct.en.svg" >}})

## 1. Inspect the first execution

After the `independent` scenario finishes, keep the cluster and set `KUBECONFIG` to the path printed by the harness. Compare the workflow and the current ConfigMap.

```bash
kubectl -n platform-system get iacstack independent -o yaml
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=independent
kubectl -n e2e-target get configmap independent \
  -o jsonpath='{.data.network\.json}'
```

The harness updates the input once. Record the result you see before trying the next change.

## 2. Change the desired state


```bash
kubectl -n platform-system patch iacstack independent --type=merge \
  -p '{"spec":{"inputs":{"cidr":"10.84.0.0/16"}}}'
kubectl -n platform-system get iacstack independent -w
```

Wait for the new execution to finish. Repeat the ConfigMap query and verify the new CIDR is `10.84.0.0/16`. This direct integration reports the result without a claim or a human approval.

## 3. Keep or remove the environment

Keep the cluster for the [manual approval workflow]({{< relref "/docs/tutorials/manual-approval" >}}). To finish, use the cleanup commands in [Get started]({{< relref "/docs/getting-started" >}}).

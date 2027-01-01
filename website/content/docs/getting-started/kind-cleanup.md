---
title: "Cleanup on an existing cluster"
description: "Kind · Terraform · Argo / Tekton"
weight: 13
---

Use only on the [Kind Quickstart]({{< relref "/docs/getting-started/quickstart" >}}) test cluster. Check the context, identity and resources before changing intent. Resolve pending changes first. The example uses `Retain`. Request destruction before deleting the stack to remove the managed resources.

```bash
kubectl config current-context
kubectl get iacstacks,deployments,services -n iacstack-quickstart
```

If you created `echo-stack`, run this sequence for it first, replacing `web-stack` throughout. Repeat for `web-stack`.

```bash
kubectl patch iacstack web-stack -n iacstack-quickstart --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"PLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

Check that only resources belonging to this stack will be removed. Substitute the reviewed ID for `PLAN_ID`.

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m &&
  kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
```

Confirm `Verified` and `Confirmed` before deleting the intent.

```bash
kubectl delete iacstack web-stack -n iacstack-quickstart
```

### Dedicated installation

Inspect both manifests from step 4 before removing the installation. `resources.yaml` includes the entire namespace, state PVC and cluster RBAC. Preserve shared or active resources. After keeping the evidence you need, remove only this test’s histories and review Secrets by execution identity. Choose the installed engine.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

```bash
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.1/terraform-nginx/workflow.yaml
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml
helm uninstall iacstack-controller -n iacstack-system
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.1/terraform-nginx/tekton/workflow.yaml
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/resources.yaml
helm uninstall iacstack-controller -n iacstack-system
```

{{< engine-part "end" >}}

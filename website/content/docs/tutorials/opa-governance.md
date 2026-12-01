---
title: OPA governance workflow
weight: 30
---

**Release-based alternative:** [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}) includes manual approval and OPA policy on the quickstart cluster without local image builds. The exercise below uses the development harness.

Use policy to choose what happens after plan. The controller coordinates the attempt. The workflow evaluates OPA, optionally pauses for a person, and obtains authorization before apply.

![OPA policy decision and execution]({{< site-asset "diagrams/execute-selected-workflow.svg" >}})

## 1. Run the governed scenario

Use the prerequisites from [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}) and execute the governed scenario from the repository root.

```bash
python tests/e2e/run.py --engine tofu --scenario governed --keep-cluster
```

The harness creates a new Kind cluster, checks each result, and prints the kubeconfig. Use `--engine terraform` to repeat with Terraform.

## 2. Compare the policy decisions

| Input or event | Decision in the lab | Expected target |
| --- | --- | --- |
| Create baseline `10.81.0.0/16` | `AutoApply` | ConfigMap is created after claim. |
| Change to `10.82.0.0/16` | `RequireApproval` | Target stays at the previous value while the workflow waits. |
| Request `192.168.0.0/16` | `Deny` | The attempt reports `PolicyDenied` and preserves the target. |

## 3. Observe two drift corrections

The harness edits the ConfigMap outside the stack and waits for the scheduled check. With the baseline input, the policy allows automatic correction. With the reviewed input, the policy waits for human approval before restoring the declared value. Inspect the matching workflows and the stack status.

```bash
kubectl -n platform-system get iacstack opa -o yaml
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=opa
kubectl -n e2e-target get configmap opa \
  -o jsonpath='{.data.network\.json}'
```

To exercise a gate yourself, use the [manual approval workflow]({{< relref "/docs/tutorials/manual-approval" >}}). Follow the cluster cleanup in [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}).

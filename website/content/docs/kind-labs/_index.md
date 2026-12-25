---
title: Kind labs
description: Create ConfigMaps with approval, compare OPA decisions and recover from drift in a local Kind cluster.
weight: 11
toc_hide: true
hide_summary: true
---

**Local · No AWS · Kind quickstart complete · Set aside 10–15 min per exercise.**

[All hands-on labs]({{< relref "/docs/labs" >}})


Run these exercises in the disposable cluster from [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}), where the first direct apply creates the `hello-stack` ConfigMap. All resources and IaC state stay in Kubernetes. No AWS account, credentials, S3 bucket or EKS cluster is needed.

| Exercise | What you will observe |
| --- | --- |
| [Direct apply]({{< relref "/docs/getting-started/quickstart" >}}) | The runner validates, plans and creates a ConfigMap without a gate. |
| [Manual approval](#1-manual-approval) | A human reviews the saved plan and chooses whether to apply it; no OPA evaluation. |
| [OPA governance](#2-opa-governance) | Rego allows one planned ConfigMap and denies another. |
| [Drift](#3-change-a-configmap-outside-the-workflow) | An out-of-band edit is corrected on the next periodic check. |

Use chart v0.5.0 for the controller. The preserved compatibility templates still pin the v0.4.0 runner; they exercise Continuous workflows, not individual RunRequests. For a first stack on the current release, start with [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}).

## Recommended learning order

After the existing direct bootstrap, prioritize the manual approval exercise, then compare direct apply, OPA and drift. These compatibility templates use legacy approval; the managed-approval manual-first quickstart requires separate qualification. Do not treat a successful local ConfigMap exercise as proof of EKS IAM, S3 locking or artifact permissions.

## Prepare the workflow examples

Have Git installed to fetch the examples from the default branch (`main`).

For approval and OPA, stay in the `quickstart` directory from the installation and keep the `kind-iacstack-quickstart` context. You need `jq` to inspect Argo status and a default StorageClass so Argo can provision a workspace PVC. Allow the direct attempt to finish before upgrading the chart. The drift exercise uses only the direct workflow and can be run without this preparation.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart || {
  printf '%s\n' 'Select kind-iacstack-quickstart before continuing.' >&2
  exit 1
}
kubectl get storageclass
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.5.0
{{< lab-assets "consumer" >}}
{{< lab-assets "kind-lab" >}}
kubectl apply -k consumer
kubectl apply -f kind-lab/manual-workflow.yaml
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values kind-lab/controller-values.yaml --wait --timeout 4m
```

Inspect the [workflow alias values]({{< site-asset "examples/kind-lab/controller-values.yaml" >}}), [manual workflow]({{< site-asset "examples/kind-lab/manual-workflow.yaml" >}}) and [governed workflow]({{< site-asset "examples/consumer/workflow.yaml" >}}). The Helm values preserve the direct alias and register `manual-lab` and `governed-lab`. These workflows use the account and namespace-scoped permissions from the quickstart; the consumer manifests add claim permissions for their three named stacks. Do not use these values to overwrite an unrelated controller installation.


**Where is the logic?** Both workflows call the same [plan]({{< site-asset "examples/consumer/scripts/plan.sh" >}}) and [apply]({{< site-asset "examples/consumer/scripts/apply.sh" >}}) scripts. [Kustomize]({{< site-asset "examples/consumer/kustomization.yaml" >}}) puts the scripts and the [Rego rule]({{< site-asset "examples/consumer/policies/policy.rego" >}}) in separate ConfigMaps. Only the OPA workflow reads the rule. In both, review the plan in the Argo log. See [the EKS lab file map]({{< relref "/docs/eks-labs" >}}#how-to-read-the-lab-files) for examples of optional HTML reports.

## 1. Manual approval

The [manual stack]({{< site-asset "examples/kind-lab/manual.yaml" >}}) selects `manual-lab`. Argo reuses the published plan and apply steps, but a human decides after reading the plan. The `inspect-plan` step checks only whether the plan has changes; it does not run Rego. If a plan has no changes during normal reconciliation, the workflow reports `NoChanges` without asking for approval.

```bash
kubectl apply -f kind-lab/manual.yaml
kubectl -n platform-system get iacstack consumer-manual -w
```

When the stack is waiting for approval, stop the watch with Ctrl+C. The ConfigMap should still be absent. Find the Workflow and the pending approval node:

```bash
kubectl -n iacstack-quickstart get configmap consumer-manual --ignore-not-found
WORKFLOW=$(kubectl -n platform-system get iacstack consumer-manual \
  -o jsonpath='{.status.execution.workflow}')
NODE_ID=$(kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq -er '.status.nodes | to_entries[] | select(.value.type == "Suspend" and .value.phase == "Running") | .key')
printf '%s\n' "$WORKFLOW" "$NODE_ID"
```

In the [Argo UI]({{< relref "/docs/operations/argo-ui" >}}), open that Workflow and read the `plan` node logs. With the default server from the quickstart, you can also stream logs from the terminal:

```bash
kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows logs "$WORKFLOW"
```

Choose `Approve` only after confirming the plan creates the lab ConfigMap. To try rejection instead, replace `Approve` with `Reject` in the block below.

```bash
DECISION=Approve
test -n "$NODE_ID" && kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector "id=$NODE_ID,phase=Running" \
  --output-parameter "approval=$DECISION" --phase Succeeded
```

Wait for the workflow to finish, then verify the target and the stack:

```bash
kubectl -n platform-system get iacstack consumer-manual \
  -o jsonpath='{.status.result.outcome}{" "}{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get configmap consumer-manual --ignore-not-found \
  -o jsonpath='{.data.message}{"\n"}'
```

Approve: the saved plan applies and the value is `Hello from manual`. Reject on first creation: the stack reports `ApprovalRejected` and the ConfigMap is absent. To open a new attempt for the opposite decision, change `spec.inputs.message` in `kind-lab/manual.yaml`, apply it again and fetch the new Workflow name. Rejecting an update preserves the previous value.

## 2. OPA governance

Both [auto.yaml]({{< site-asset "examples/consumer/auto.yaml" >}}) and [deny.yaml]({{< site-asset "examples/consumer/deny.yaml" >}}) select `governed-lab`. The `policy` node evaluates the sample `policy.rego` against the plan summary. The templates use different `policy_mode` inputs to demonstrate two outcomes, not a production policy.

```bash
kubectl apply -f consumer/auto.yaml -f consumer/deny.yaml
kubectl -n platform-system get iacstack consumer-auto consumer-deny -w
```

Once both attempts finish, stop the watch. Open the corresponding Workflows from each stack’s `status.execution.workflow` and inspect the `policy` node output. Expect `AutoApply` for `consumer-auto` and `Deny` for `consumer-deny`. Verify that only the allowed ConfigMap exists:

```bash
kubectl -n iacstack-quickstart get configmap consumer-auto \
  -o jsonpath='{.data.message}{"\n"}'
kubectl -n iacstack-quickstart get configmap consumer-deny --ignore-not-found
kubectl -n platform-system get iacstack consumer-deny \
  -o jsonpath='{.status.result.reason}{"\n"}'
```

The first command prints `Hello from auto`. The second prints nothing. The third prints `PolicyDenied`.

## 3. Change a ConfigMap outside the workflow

Use the `hello-stack` ConfigMap from direct apply. Enable a short reconciliation interval and wait for the stack to be ready before patching the target. Leave the intent’s message unchanged.

```bash
kubectl -n platform-system patch iacstack hello-stack --type=merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":"30s"}}}'
kubectl -n platform-system get iacstack hello-stack -w
```

After the stack is ready, stop the watch and make the out-of-band edit:

```bash
DESIRED_MESSAGE=$(kubectl -n platform-system get iacstack hello-stack \
  -o jsonpath='{.spec.inputs.message}')
printf '%s\n' "$DESIRED_MESSAGE"
kubectl -n iacstack-quickstart patch configmap hello-stack --type=merge \
  -p '{"data":{"message":"changed out of band"}}'
kubectl -n iacstack-quickstart get configmap hello-stack \
  -o jsonpath='{.data.message}{"\n"}' -w
```

Within the next successful periodic reconciliation, the message returns to `DESIRED_MESSAGE`. Stop the watch, check the stack’s execution and inspect the completed workflow logs:

```bash
kubectl -n platform-system get iacstack hello-stack \
  -o jsonpath='{.status.execution.trigger}{" "}{.status.execution.workflow}{"\n"}'
```

Look for `DriftCheck` and review the workflow logs for the plan that corrected the change. The simple direct runner demonstrates recovery without a separate policy or drift notification; later checks may report no changes.

Kind regression log excerpt: the out-of-band edit was corrected to the test’s declared value without editing the IaCStack. [GitHub Actions run](https://github.com/iacstack/iac-stack-controller/actions/runs/46930491127/job/143637524707).

![The plan reverses the out-of-band edit and apply updates one resource]({{< site-asset "diagrams/kind-drift-evidence.en.svg" >}})

## Clean up

When finished, delete only the disposable cluster you created for the lab. This removes its ConfigMaps, Kubernetes backend state and workflow PVCs. Do not run this cleanup on a shared cluster.

```bash
kind delete cluster --name iacstack-quickstart
```

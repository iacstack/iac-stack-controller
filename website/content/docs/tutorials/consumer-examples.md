---
title: Consumer examples
description: Run governed workflows using release artifacts, without a development build.
weight: 75
---

For a guided local walkthrough of direct apply, approval, OPA, and drift, start with the [Kind labs]({{< relref "/docs/kind-labs" >}}). This page walks through the governed example reused in the exercises.

Complete [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}) in Kind or [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) in an isolated existing Kubernetes cluster with Linux/amd64 nodes. Use the same context, namespace names and downloaded quickstart files. The direct quickstart supplies the ServiceAccount, target namespace and backend permissions. This lab requires a default dynamic StorageClass, jq and Argo server access for approval. It uses release v0.1.0-alpha.2; update every runner tag consistently when using another version.

## Install
Drain active attempts first. The values file replaces the integration list and retains the original direct alias, not arbitrary aliases added later.

```bash
BASE=https://iacstack.io/examples/consumer
for file in workflow.yaml controller-values.yaml auto.yaml manual.yaml deny.yaml; do
  curl -fsSL "$BASE/$file" -o "consumer-$file"
done
kubectl config current-context
# Confirm this is your intended isolated sandbox context before applying.
kubectl get storageclass
kubectl apply -f consumer-workflow.yaml
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values consumer-controller-values.yaml --wait --timeout 4m
```

If the plan pod stays Pending, inspect the PVC with `kubectl -n argo-workflows get pvc` and check scheduling events. An EKS cluster without default dynamic provisioning stopped here. The EKS lab variant used S3 for state and inter-pod artifacts. If you rename a stack, also update resourceNames on the claim Role for iacstacks/status.

Files: [workflow.yaml]({{< site-asset "examples/consumer/workflow.yaml" >}}) · [controller-values.yaml]({{< site-asset "examples/consumer/controller-values.yaml" >}}) · [auto.yaml]({{< site-asset "examples/consumer/auto.yaml" >}}) · [manual.yaml]({{< site-asset "examples/consumer/manual.yaml" >}}) · [deny.yaml]({{< site-asset "examples/consumer/deny.yaml" >}}).

## Run three outcomes

```bash
kubectl apply -f consumer-auto.yaml
kubectl apply -f consumer-manual.yaml
kubectl apply -f consumer-deny.yaml
kubectl -n platform-system get iacstack -w
```

| Stack | Policy | Expected result |
| --- | --- | --- |
| consumer-auto | AutoApply | ConfigMap created after claim |
| consumer-manual | RequireApproval | Wait for approval before mutation |
| consumer-deny | Deny | Blocked; no ConfigMap |
Stop watching once the manual stack is waiting and other attempts finish. Review the plan logs (only non-sensitive lab ConfigMap data). Use [Argo UI]({{< relref "/docs/operations/argo-ui" >}}) or the following terminal commands:

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack consumer-manual \
  -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json | \
  jq -r '.status.nodes | to_entries[] | select(.value.type == "Suspend" and .value.phase == "Running") | .key'
```

Set the actual running node ID and choose Approve or Reject:

```bash
NODE_ID="paste-running-node-id"
DECISION=Approve
kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector "id=$NODE_ID,phase=Running" \
  --output-parameter "approval=$DECISION" --phase Succeeded
```

Verify:

```bash
kubectl -n platform-system get iacstack consumer-auto consumer-manual consumer-deny
kubectl -n iacstack-quickstart get cm consumer-auto
kubectl -n iacstack-quickstart get cm consumer-manual --ignore-not-found
kubectl -n iacstack-quickstart get cm consumer-deny --ignore-not-found
```

On rejection of the first creation, the manual ConfigMap should be absent; on rejection of an update, its old value is preserved. Inspect the stack condition. Change the manual message input to trigger a new intent and test another decision. Normal apply denies delete actions; explicit destroy requires approval.

For Terraform, update every OpenTofu runner image and both IAC_ENGINE values before installing on a fresh lab. Checkov and Infracost remain [security review]({{< relref "/docs/tutorials/checkov-security-review" >}}) and [cost review]({{< relref "/docs/tutorials/infracost-review" >}}) plan-only exercises and reusable templates, not preinstalled full apply workflows. The new manifests are educational; full execution from public registry is a release acceptance check, not yet verified. Delete the cluster only if you created it for this lab in Kind. For existing clusters, follow the Helm lifecycle guide and remove only resources you created after checking state ownership.

Next: [Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

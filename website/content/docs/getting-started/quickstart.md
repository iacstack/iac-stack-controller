---
title: Quickstart · Kind · PVC
linkTitle: Kind · PVC
description: Create the hello-stack ServiceAccount with OpenTofu.
weight: 10
---

**[Start with Terraform and NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Serve a page with two replicas, scale to five and approve the drift correction in IaC Stack. Review both plans and inspect the Terraform apply logs for each run.

## ServiceAccount · OpenTofu {#opentofu}

Create the hello-stack ServiceAccount with OpenTofu. Use Bash, kubectl, Helm 3+, curl and jq in an empty folder. Stop on error.

Start Docker with Linux containers. Install Kind 0.30.0 and use KUBECONFIG pointing to a new file.

## 1. Prepare your session {#plugin-download}

**Required:** [Install kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) and check the version.

{{< engine-tabs >}}

Choose one engine before starting. Use the same terminal throughout.

{{< engine-part "argo" >}}

Use the default StorageClass for state and plans. Use only sample data. Workflow readers can see the plan.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

**Preview for 0.8.5.** The platform must provide the [approved kit and extended runner]({{< relref "/docs/getting-started/adoption-kit" >}}), a private POSIX StorageClass and compatible Linux nodes. The base runner lacks Python and kubectl.

Enable CustomRun approval and protect the review Secrets.

{{< engine-part "end" >}}

```bash
set -eo pipefail
umask 077
: "${KUBECONFIG:?}"
test ! -e "$KUBECONFIG"
kind get clusters
```

Stop if the name is in use.

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

## 2. Install the workflow engine {#step-2}

Skip components already provided by the platform.

{{< engine-part "argo" >}}

```bash
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook --timeout=5m
```

{{< engine-part "end" >}}

## 3. Install the IaC Stack Controller {#step-3}

The chart defaults to `watchAllNamespaces: true`. These values limit stacks to `platform-system` and select the execution namespace and ServiceAccount. Skip installation for a matching profile.

{{< engine-part "argo" >}}

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml -o values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Create only missing, dedicated namespaces.

```bash
kubectl create namespace iacstack-quickstart
kubectl create namespace tekton-pvc
```

{{< lab-file "adoption/tekton-pvc-values.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/tekton-pvc-values.yaml -o values.yaml
```

{{< engine-part "end" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace -f values.yaml --wait
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackclaims.iacstack.io
```

## 4. Register the workflow {#step-4}

{{< engine-part "argo" >}}

This file creates the dedicated account, permissions, PVC and template. Use only unused names.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/quickstart-manual.yaml -o workflow.yaml
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/tekton-pvc-access.yaml" >}}

{{< lab-file "adoption/tekton-pvc.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/tekton-pvc-access.yaml -o access.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/tekton-pvc.yaml -o workflow.yaml
```

In `access.yaml`, replace `STORAGE_CLASS`. In `workflow.yaml`, replace **every** `KIT_HTTPS_URL`, `KIT_COMMIT` (full SHA) and `RUNNER_IMAGE_DIGEST` (full image with digest).

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml
kubectl create -f access.yaml
```

```bash
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

## 5. Submit the intent {#step-5}

{{< engine-part "argo" >}}

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml -o stack.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/pvc-intent.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/4d586e1bbd83fe9ceb63e2d1a0ccbffa215a1977/website/static/examples/adoption/pvc-intent.yaml -o stack.yaml
```

Set `MODULE_COMMIT` in `stack.yaml` to the approved commit of the hello root.

{{< engine-part "end" >}}

Create a new stack only. Keep its UID for cleanup.

```bash
STACK_UID=$(kubectl create -f stack.yaml -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl iacstack status hello-stack -n platform-system
```

## 6. Review and approve the plan {#review}

Wait for the current attempt. Read the entire review. Stop on an error or digest mismatch.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
kubectl iacstack steps hello-stack -n platform-system
read -r GEN WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack hello-stack -o json |
  jq -er --arg uid "$STACK_UID" 'select(.metadata.uid==$uid and .metadata.generation==.status.observedGeneration) |
  .metadata.generation as $g | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID and (.approval.planID|length)>0) |
  [$g,.workflowUID,.approval.planID] | @tsv')
kubectl iacstack plan hello-stack -n platform-system
```

{{< engine-part "argo" >}}

Expect `1 to add, 0 to change, 0 to destroy`, hello-stack, Hello from Kind and disabled token automount.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Expect only `create: 1` for apply. Match the source, script commits, inputs and actual target. The review summarizes actions.

{{< engine-part "end" >}}

### Approve this attempt {#decision}

Approve only the reviewed ID within one hour. If it changes, start step 6 again. The controller must then authorize the operation and the runner must claim it.

```bash
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
test "$STACK_UID:$GEN:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.metadata.generation}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

## 7. Verify the result {#verified}

Confirm `Verified / Confirmed` for this attempt. Keep the evidence. Never retry an uncertain apply.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status hello-stack -n platform-system
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.metadata.generation}:{.status.observedGeneration}:{.status.execution.workflowUID}:{.status.execution.reason}:{.status.execution.closure}')" = "$STACK_UID:$GEN:$GEN:$WORKFLOW_UID:Verified:Confirmed"
```

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.uid}{" "}{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Save the account UID. Expect the message from the intent and `false`.

{{< engine-part "argo" >}}

[Optional Argo drift exercise]({{< relref "/docs/tutorials/manual-drift" >}})

{{< engine-part "end" >}}

## 8. Destroy and clean up {#cleanup}

Replace `SERVICE_ACCOUNT_UID` with the recorded UID and confirm the cluster. With Retain, deleting the stack alone leaves the resource.

```bash
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')" = "SERVICE_ACCOUNT_UID"
kubectl -n platform-system patch iacstack hello-stack --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Repeat [step 6](#review) with the **new** Plan ID. Approve only the deletion of this target. Then return here.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.metadata.generation}:{.status.observedGeneration}:{.status.execution.workflowUID}:{.status.execution.reason}:{.status.execution.closure}')" = "$STACK_UID:$GEN:$GEN:$WORKFLOW_UID:Verified:Confirmed"
TARGET=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
test -z "$TARGET"
```

Only after confirmed destruction and target absence, remove your own objects. Retain the state and receipts on any uncertainty.

```bash
test -n "$STACK_UID"
test "$(kubectl get -f stack.yaml -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl delete -f stack.yaml
```

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

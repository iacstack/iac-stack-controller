---
title: Tekton Quickstart · Kubernetes with PVC
description: Create a ServiceAccount with OpenTofu on an existing cluster using its StorageClass.
weight: 16
---

**v0.8.5 · Tekton Pipelines** Create a ServiceAccount with OpenTofu on an existing cluster using its StorageClass.

Use one empty directory in Bash on Linux/WSL amd64 with kubectl, Helm 3+, curl, sed, jq, unzip and sha256sum. Stop on error. Have the platform’s **HTTPS kit URL, commit SHA and extended runner image digest** ready. The base runner lacks Python 3 and kubectl. This path runs without Argo.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Platform setup · prepare the kit and runner if needed" >}}

## 1. Install the kubectl iacstack plugin {#plugin-download}

{{< plugin-install >}}

Select a dedicated test cluster using its own kubeconfig. Check the current context before proceeding.

```bash
set -euo pipefail
umask 077
read -rp 'Lab kubeconfig path: ' KUBECONFIG
test -f "$KUBECONFIG"
export KUBECONFIG
CTX=$(kubectl config current-context)
echo "$CTX"
PROFILE=pvc
```

Choose a StorageClass that provisions ReadWriteOnce volumes.

```bash
kubectl get nodes
kubectl get storageclass
read -rp 'StorageClass: ' SC
kubectl get storageclass "$SC"
```

## 2. Install the workflow engine {#step-2}

{{< engine-tabs "2" "kubernetes" >}}

Use the installation blocks only for components missing from this isolated lab. If the platform already provides the matching controller profile, runner account, RBAC and PVCs, run the input checks and skip profile installation.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

## 3. Install the IaC Stack Controller {#step-3}

{{< engine-tabs "3" "kubernetes" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" >}}

## 4. Generate, validate and register the Pipeline {#step-4}

{{< engine-tabs "4" "kubernetes" >}}

The expandable YAML is illustrative. Generate `workflow.yaml` with your values and inspect that file before applying it.

{{< lab-file "tekton-lab/kubernetes-pipeline-example.yaml" >}}

```bash
WF=tekton-hello EXEC=tekton-pvc STACK=hello-stack
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name "$WF" --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class "$SC" \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
cat "$WF/workflow.yaml"
```

Check the image digest, commit, account and backend. C09 runs offline. After review, register only the Pipeline on the cluster.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 5. Submit the stack intent {#step-5}

{{< engine-tabs "5" "kubernetes" >}}

The example uses `Continuous`. Creating the stack starts the plan.

Check the rendered intent before creating it. Its `workflowRef.name` must match `$WF` and its source must use the reviewed kit commit.

{{< lab-file "tekton-lab/pvc-stack.yaml" >}}

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Create the stack and check its initial status. The PipelineRun will pause at a CustomRun for your decision.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
```

## 6. Review and approve the plan {#step-6}

{{< engine-tabs "6" "kubernetes" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Expect one creation and no other action. After `Ready / Verified / Confirmed`, verify the target.

## 7. Verify the resource {#verified}

{{< engine-tabs "7" "kubernetes" >}}

```bash
SA_UID=$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Expect two `Bound` PVCs, `Hello from Tekton` and `automount=false`.

## 8. Destroy the resource and clean up {#step-8}

{{< engine-tabs "8" "kubernetes" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "tekton-kind-cleanup" >}}

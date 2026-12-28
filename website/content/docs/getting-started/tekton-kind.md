---
title: Tekton Quickstart · Kind with PVC
description: Create a ServiceAccount on Kind with OpenTofu, manual approval and local PVCs.
weight: 15
---

**v0.8.5 · Tekton Pipelines** Create a ServiceAccount on Kind with OpenTofu, manual approval and local PVCs.

Use one empty directory in Bash on Linux/WSL amd64 with kubectl, Helm 3+, curl, sed, jq, unzip and sha256sum. Stop on error. Have the platform’s **HTTPS kit URL, commit SHA and extended runner image digest** ready. The base runner lacks Python 3 and kubectl. This path runs without Argo.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Platform setup · prepare the kit and runner if needed" >}}

## 1. Install the kubectl iacstack plugin {#plugin-download}

{{< plugin-install >}}

Start Docker. Stop if `tekton-lab` already exists. Use a separate kubeconfig for this disposable cluster.

```bash
set -euo pipefail
umask 077
```

{{< quickstart-extra "Install Kind if needed" >}}

```sh
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
kind get clusters
export KUBECONFIG="$PWD/tekton-kind.yaml"
test ! -e "$KUBECONFIG"
```

If the name is free, create the cluster.

```bash
kind create cluster --name tekton-lab --image kindest/node:v1.35.0 --kubeconfig "$KUBECONFIG" --wait 2m
CTX=kind-tekton-lab
test "$(kubectl config current-context)" = "$CTX"
kubectl get nodes
kubectl get storageclass standard
PROFILE=pvc SC=standard
```

## 2. Install the workflow engine {#step-2}

{{< engine-tabs "2" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

## 3. Install the IaC Stack Controller {#step-3}

{{< engine-tabs "3" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" >}}

## 4. Generate, validate and register the Pipeline {#step-4}

{{< engine-tabs "4" "kind" >}}

The expandable YAML is illustrative. Generate `workflow.yaml` with your values and inspect that file before applying it.

{{< lab-file "tekton-lab/kind-pipeline-example.yaml" >}}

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

{{< engine-tabs "5" "kind" >}}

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

{{< engine-tabs "6" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Expect one creation and no other action. After `Ready / Verified / Confirmed`, verify the target.

## 7. Verify the resource {#verified}

{{< engine-tabs "7" "kind" >}}

```bash
SA_UID=$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Expect two `Bound` PVCs, `Hello from Tekton` and `automount=false`.

## 8. Destroy the resource and clean up {#step-8}

{{< engine-tabs "8" "kind" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "" >}}

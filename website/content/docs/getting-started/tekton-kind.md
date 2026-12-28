---
title: Tekton Quickstart · Kind with PVC
description: Create a ServiceAccount on Kind with OpenTofu, manual approval and local PVCs.
weight: 15
---

**v0.8.5 · Tekton Pipelines** Create a ServiceAccount on Kind with OpenTofu, manual approval and local PVCs.

Use one private, empty directory in Bash on Linux/WSL amd64. Keep this shell open and stop on errors. Use kubectl, Helm 3+, curl, jq, unzip and sha256sum.

Use sed, a reviewed HTTPS kit commit and a compatible extended 0.8.5 runner digest with Git, Python 3, kubectl and iacstack. The base image alone is insufficient.

Use Docker and Kind on Linux amd64.

Reserve `tekton-pvc/qs-pvc`, two PVCs and `iacstack-quickstart` for the target.

## 1. Prepare the session

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Install the CLI if missing · v0.8.5" >}}

{{< quickstart-extra "Install Kind if needed" >}}

```sh
set -e
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

Use a new cluster named tekton-lab.

```bash
set -euo pipefail
umask 077
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
export KUBECONFIG="$PWD/tekton-kind.yaml"
test ! -e "$KUBECONFIG"
kind create cluster --name tekton-lab --image kindest/node:v1.35.0 --kubeconfig "$KUBECONFIG" --wait 2m
CTX=kind-tekton-lab
PROFILE=pvc SC=standard
```

## 2. Install Tekton and the controller

Use the existing platform profile if it matches. For a new cluster complete the installation panels in order. Keep the Controller and stacks in `platform-system`.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Prepare the kit and extended runner" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Install Tekton Pipelines 1.18.0" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Install Controller, permissions and PVCs" >}}

{{< lab-file "tekton-lab/pvc-values.yaml" >}}

{{< lab-file "tekton-lab/pvc-prereqs.yaml" >}}

If using a prepared profile, check its runner identity, permissions and storage before continuing.

Confirm that only this lab owns the target name and state.

## 3. Generate, validate and register the Pipeline

The expandable YAML is illustrative. Generate `workflow.yaml` with your values and inspect that file before applying it.

{{< lab-file "tekton-lab/kind-pipeline-example.yaml" >}}

```bash
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name tekton-hello --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class "$SC" \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output tekton-hello
kubectl iacstack contract validate "tekton-hello/workflow.yaml"
cat "tekton-hello/workflow.yaml"
```

Inspect the image digest, source revision, account and backend. Register the reviewed Pipeline.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n tekton-pvc create -f "tekton-hello/workflow.yaml"
```

## 4. Submit the stack intent

The example uses `Continuous`. Creating the stack starts the plan.

Check the rendered intent before creating it. Its `workflowRef.name` must match `tekton-hello` and its source must use the reviewed kit commit.

{{< lab-file "tekton-lab/pvc-stack.yaml" >}}

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Create the stack and check its initial status. The PipelineRun will pause at a CustomRun for your decision.

```bash
STACK_UID=$(kubectl create -f "$SESSION/stack.yaml" -o jsonpath='{.metadata.uid}')
```

## 5. Review the pending plan {#review}

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
read -r WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack hello-stack -o json |
  jq -er --arg u "$STACK_UID" 'select(.metadata.uid==$u) | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID) | [.workflowUID,.approval.planID] | @tsv')
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
kubectl iacstack plan hello-stack -n platform-system
```

Check the operation, target and revisions. Require one create, one delete for destroy or only the expected tag update for drift. The CustomRun waits for your decision.

### Decide once {#decision}

Approve only what you reviewed. To decline, use `reject` instead and stop. If the context or IDs change, restart the review. Technical authorization and the runner claim still apply.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$STACK_UID:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o json |
  jq -e --arg w "$WORKFLOW_UID" '.status.execution | select(.workflowUID==$w and .reason=="Verified" and .closure=="Confirmed") | {result,reason,closure}'
```

Require `Ready` on creation or `Destroyed` on removal, with `Verified / Confirmed`. Stop on any other result.

## 6. Verify the resource {#verified}

```bash
SA_UID=$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')
kubectl -n tekton-pvc get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Expect two `Bound` PVCs, `Hello from Tekton` and `automount=false`.

## 7. Destroy and clean up {#cleanup}

Stop any test timer. Retain leaves resources behind if you delete the stack first.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')" = "$SA_UID"
kubectl -n platform-system patch iacstack hello-stack --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Repeat [step 5](#review) with **new IDs** for this deletion only. Require Destroyed, Verified and Confirmed. Keep all evidence if uncertain.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.workflowUID}')" = "Destroyed:$WORKFLOW_UID"
ABSENT=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
test -z "$ABSENT"
kubectl -n platform-system delete iacstack hello-stack
kubectl -n tekton-pvc delete pipeline tekton-hello
```

{{< quickstart-section "/docs/getting-started/tekton-review" "tekton-kind-cleanup" "" >}}

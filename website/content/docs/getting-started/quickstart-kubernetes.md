---
title: Argo Quickstart · Kubernetes with PVC
description: Use OpenTofu and manual approval in an isolated test cluster you already have.
weight: 9
---

**First result** Approve one OpenTofu plan and read `Hello from Kind` on the new ServiceAccount. The sample uses this text even on an existing cluster.

## 1. Prepare the CLI and cluster

Use one private, empty directory in Bash on Linux/WSL amd64. Keep this shell open and stop on errors. Use kubectl, Helm 3+, curl, jq, unzip and sha256sum.

Use kubectl already connected to a dedicated test cluster with Linux amd64 nodes and a default dynamic StorageClass for two 1 Gi volumes. Reserve platform-system, argo-workflows and iacstack-quickstart for this installation.

```bash
set -euo pipefail
umask 077
CTX=$(kubectl config current-context)
kubectl get storageclass
```

{{< quickstart-extra "Install the v0.8.5 plugin" >}}

Download both [release files](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5) and verify the ZIP. Stop if the checksum differs.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.5
for file in kubectl-iacstack-v0.8.5-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.5
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Extract into a new directory and check the version. In a new terminal, export the same PATH again.

```bash
BIN="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$BIN"
mkdir -p "$BIN"
unzip -q "$ASSET" -d "$BIN"
chmod +x "$BIN/kubectl-iacstack"
export PATH="$BIN:$PATH"
kubectl plugin list
kubectl iacstack version
test "$(kubectl iacstack version)" = "kubectl-iacstack $VERSION"
```

Expect one plugin and `kubectl-iacstack v0.8.5`. Resolve duplicate plugins before continuing.

{{< /quickstart-extra >}}

## 2. Install Argo Workflows and the controller

For a new installation only. Reserve the names in the manifests and restrict writers. Never replace shared objects.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
REF=v0.8.5
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## 3. Inspect and register the workflow

Review the scoped runner, claim permissions, state PVC and `iacstack-kind-review` template. The saved plan has its own volume.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-manual.yaml"
```

## 4. Submit the stack intent

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
STACK_UID=$(kubectl create -f "$LAB/quickstart-stack.yaml" -o jsonpath='{.metadata.uid}')
kubectl iacstack status hello-stack -n platform-system
```

## 5. Review the pending plan {#review}

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
read -r WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack hello-stack -o json |
  jq -er --arg u "$STACK_UID" 'select(.metadata.uid==$u) | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID) | [.workflowUID,.approval.planID] | @tsv')
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
kubectl iacstack plan hello-stack -n platform-system
```

Expect one creation of `hello-stack` in `iacstack-quickstart`, message `Hello from Kind` and automount disabled. For destroy expect only its removal.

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

Look for `Hello from Kind false`. Keep logs private.

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
kubectl -n argo-workflows get pvc iacstack-kind-state
```

{{< quickstart-extra "Optional · drift and requests" >}}

Before cleanup, try [drift]({{< relref "/docs/tutorials/manual-drift" >}}) or [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}).

{{< /quickstart-extra >}}

## 7. Clean up {#cleanup}

Retain keeps the account if you delete the stack first. Request destroy, then repeat [step 5](#review) with new IDs.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl -n platform-system patch iacstack hello-stack --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

After Destroyed, require the resource to be absent. Preserve evidence and state on uncertainty.

```bash
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.reason}')" = Destroyed:Verified
test -n "$STACK_UID"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
TARGET=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
test -z "$TARGET"
kubectl -n platform-system delete iacstack hello-stack
```

{{< quickstart-extra "Operator · dedicated installation only" >}}

Check ownership and save logs before releasing the lab PVC. Leave shared namespaces, cluster and CRDs intact. Check retained disks.

```bash
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-kind-state --timeout=2m
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
```

{{< /quickstart-extra >}}

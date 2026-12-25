---
title: Kind quickstart with manual approval
description: Review an OpenTofu plan and decide whether it can create a ConfigMap on your computer.
weight: 10
---

Create your first ConfigMap with manual approval. You will read the plan, check that the resource is still absent and choose **approve** or **reject**.

**You need** a running Docker daemon, Kind, kubectl, Helm 3+, Bash, jq and sha256sum. Use Linux or WSL on x86-64 with internet access. OpenTofu runs inside the cluster. No AWS account, Go toolchain or local plugin is required.

> **Local preview.** This example still needs qualification on a clean Kind cluster. Use sample data only. Anyone who can read the Workflow can read the plain-text plan.

## 1. Create a disposable cluster

Paste the blocks in order in one terminal. Stop on any error. If a cluster named `iacstack-manual` already exists, leave it intact.

```bash
set -o pipefail
kind create cluster --name iacstack-manual --wait 2m
kubectl config current-context
```

Continue only if the context is `kind-iacstack-manual`.

## 2. Install Argo and IaC Stack

Argo runs the steps. The controller tracks the stack and records your decision.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

The [values file](https://github.com/iacstack/iac-stack-controller/blob/053fbe2c266a00b5913a7e2275bf5579f0ccf103/website/static/examples/kind-lab/quickstart-values.yaml) registers the `manual-lab` alias. The [manifest](https://github.com/iacstack/iac-stack-controller/blob/053fbe2c266a00b5913a7e2275bf5579f0ccf103/website/static/examples/kind-lab/quickstart-manual.yaml) installs permissions and one `WorkflowTemplate`. Both files use the same revision.

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/053fbe2c266a00b5913a7e2275bf5579f0ccf103/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.6.0 -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
kubectl create -f "$LAB/quickstart-manual.yaml"
```

## 3. Request a ConfigMap

The stack selects `manual-lab` and sends the message to the [OpenTofu module](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/website/static/examples/quickstart/module/main.tf). The v0.6.0 runner saves the plan on a temporary volume.

```bash
kubectl create -f - <<'YAML'
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: hello-stack
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: v0.6.0
  workflowRef:
    name: manual-lab
  inputs:
    message: Hello from Kind
  lifecycle:
    deletionPolicy: Retain
YAML
```

Wait for a pending approval. The last command should print nothing because the ConfigMap does not exist yet.

```bash
kubectl -n platform-system wait iacstack/hello-stack \
  --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
kubectl -n iacstack-quickstart get configmap hello-stack --ignore-not-found
```

## 4. Review the plan {#review}

This block reads the plan from the Workflow and checks its SHA-256 against the stack. Keep this session open to decide on that exact plan.

```bash
stack_json() { kubectl -n platform-system get iacstack hello-stack -o json; }
unset REVIEWED
SNAPSHOT=$(stack_json) &&
GATE=$(jq -ec '.status.execution | select(.approvalState == "Pending")
  | .approval | select(.pending == true)' <<< "$SNAPSHOT") &&
WF=$(jq -er '.workflow' <<< "$GATE") &&
PLAN=$(kubectl -n argo-workflows get workflow "$WF" -o json |
  jq -er --argjson g "$GATE" 'select(.metadata.uid == $g.workflowUID)
    | .status.nodes[$g.artifactNodeID].outputs.artifacts[]
    | select(.name == $g.artifact) | .raw.data | select(length > 0)') &&
HASH=$(printf '%s' "$PLAN" | sha256sum | cut -d' ' -f1) &&
test "$HASH" = "$(jq -er '.preview.sha256' <<< "$GATE")" &&
REVIEWED="$SNAPSHOT" && printf '%s\n' "$PLAN"
```

Look for **`1 to add, 0 to change, 0 to destroy`**, the name `hello-stack` and the message `Hello from Kind`. Stop if the plan is missing or shows a different change.

## 5. Approve or reject

Choose **one** decision within one hour. The command creates an `IaCStackApproval` bound to the review from step 4. The controller only authorizes application of the approved plan.

```bash
read -rp 'Approve / Reject: ' DECISION
```

Type `Approve` or `Reject` and press Enter. Then submit your decision.

```bash
case "$DECISION" in
  Approve|Reject)
    test -n "${REVIEWED:-}" &&
    stack_json | jq -e --argjson old "$REVIEWED" --arg decision "$DECISION" '
      .status.execution.approval as $g
      | select(.metadata.uid == $old.metadata.uid and .metadata.generation == $old.metadata.generation
          and .status.execution.approvalState == "Pending" and $g == $old.status.execution.approval)
      | {apiVersion:"iacstack.io/v1alpha1", kind:"IaCStackApproval",
         metadata:{namespace:.metadata.namespace, name:$g.recordName},
         spec:{stack:.metadata.name, stackUID:.metadata.uid, workflowUID:$g.workflowUID,
               nodeID:$g.nodeID, planID:$g.planID, reviewDigest:$g.preview.sha256, decision:$decision}}' |
      kubectl create -f - ;;
  *) echo 'Use Approve or Reject' ;;
esac
```

If the execution changed, repeat step 4.

## 6. Check the result

```bash
kubectl -n platform-system wait iacstack/hello-stack \
  --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl -n platform-system get iacstack hello-stack \
  -o jsonpath='{.status.execution.result}{" "}{.status.execution.reason}{" "}{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get configmap hello-stack --ignore-not-found \
  -o jsonpath='{.data.message}{"\n"}'
```

- **Approve** — look for `Verified` and the message `Hello from Kind`.
- **Reject** — look for `ApprovalRejected`. The ConfigMap remains absent.

### If the run stalls

Inspect the stack and pods. If a pod stays `Pending`, check for a default StorageClass and a bound 1 Gi volume.

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n argo-workflows get pods,pvc
```

With the [optional plugin]({{< relref "/docs/reference/operator-cli" >}}), inspect steps and logs without opening the Argo UI.

```bash
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack artifacts hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step OpenTofu-Plan
```

## 7. Delete the lab {#cleanup}

Delete only the cluster created in step 1. This also removes the ConfigMap and local OpenTofu state.

```bash
kind delete cluster --name iacstack-manual
```

To explore [direct apply]({{< relref "/docs/getting-started/quickstart-direct" >}}), [OPA or drift]({{< relref "/docs/kind-labs" >}}), use the separate cluster for those exercises.

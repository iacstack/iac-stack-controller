---
title: Add IaC Policy Gate to your workflow
linkTitle: IaC Policy Gate
description: Plan once, evaluate policy, then apply, review or stop.
weight: 35
---

Start with one ConfigMap. Create it automatically when policy allows it, ask a person before changing it, and block it when the required owner is missing. The same workflow runs with Terraform or OpenTofu.

{{< policy-gate-flow >}}

**Who does what?** IaC Stack coordinates the attempt and records its status. [IaC Policy Gate](https://policygate.iacstack.io/) evaluates the full plan JSON. Argo Workflows follows the decision. Terraform/OpenTofu applies the saved plan. The Controller stays independent of the policy engine.

This is a **learning example**, using the native Argo approval gate and local Kubernetes resources. It is not the reinforced RFC-001 audit profile or a production security baseline. When you adapt it for a team, continue with [Keeping your workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}).

## 1. Prepare a disposable example

You need Linux/WSL, Docker, Kind, kubectl, Helm, Python 3, curl and Git. Use Linux/amd64 images for this example. For the CLI route in step 4, also install an **Argo CLI compatible with the Argo installed by setup**; the UI route does not require that CLI. The setup creates its own Kind cluster and kubeconfig; it does not use an existing cluster or AWS.

[Download the complete example]({{< site-asset "examples/policy-gate/source.zip" >}}), extract it, and open a Bash terminal in that directory. Choose one engine:

```bash
set -euo pipefail
ENGINE=terraform                 # or opentofu
EXAMPLE_REVISION={{< policy-gate-revision >}}
IMAGE=iacstack-policy-example:${ENGINE}-${EXAMPLE_REVISION:0:12}
RUN=policy-gate-$(date -u +%Y%m%d%H%M%S)

bash build-runner.sh "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
bash kind-example.sh up "$RUN" "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
source "${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)/$RUN/use.sh"
```

The runner adds the verified **Gate v1.1.0** binary to the published **IaC Stack v0.4.0** runner. It bundles this example's module, small scripts and policies; no product source is rebuilt and no image is pushed. The setup installs pinned Argo and Controller charts, the template and narrowly scoped example permissions.

{{< policy-gate-file "Dockerfile" >}}

## 2. Read the workflow

The entrypoint is the sequence you are learning:

```text
prepare → plan → evaluate-policy
                    ├─ Allow → authorize → apply → verify
                    ├─ RequireApproval → review → approve / reject
                    └─ Deny → Blocked
```

`plan` writes one binary plan and derives the full JSON from it. `evaluate-policy` runs Gate and reads `deployment_decision.action`: **exit 0 alone is not approval**. A technical error, missing decision or unknown action stops before apply. NoChanges finishes without an apply step.

{{< policy-gate-file "workflow.yaml" >}}

| Input/output | Responsibility |
| --- | --- |
| `intent` | The Controller supplies intent through the Helm alias. |
| `resolved-source` | The workflow identifies the revision and target used. |
| `execution-state` | The workflow publishes progress and the policy decision. |
| `authorization-request` | Requests technical authorization for the saved plan. |
| `execution-result` | Records Verified, NoChanges or Blocked; an operational failure remains a failure. |

These envelopes belong to the [execution contract]({{< relref "/docs/reference/execution-contract" >}}). The module, policy and native Argo approval are choices of this pipeline.


The YAML is the source used by the example; `render.py` substitutes only engine name, image and source revision. Its YAML anchor shares container plumbing, not decision rules. The named scripts are short and can be read independently.

## 3. Run the Allow path

Inspect the complete IaCStack, then apply it:

```bash
cat "$IACSTACK_EXAMPLE_DIR/stack.yaml"
kubectl apply -f "$IACSTACK_EXAMPLE_DIR/stack.yaml"
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.reason}'=Verified --timeout=300s
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
kubectl -n infrastructure get configmap "policy-example-$ENGINE" -o jsonpath='{.data.message}'
```

The first plan creates an owned ConfigMap. The example policy returns Allow. The workflow maps that to `AutoApply`, requests technical authorization, claims that exact saved plan, applies it and verifies the result. Status ends at Verified.

{{< policy-gate-file "stack.yaml" >}}

## 4. Change it and review

An update to existing configuration requires a review: These commands wait for the new intent generation and an actually suspended `review` node before querying or approving. If a wait expires, inspect status and stop this sequence; do not approve an earlier attempt.

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "policy-example-$ENGINE" \
  --type merge -p '{"spec":{"inputs":{"message":"Configuration reviewed by the platform team"}}}' -o jsonpath='{.metadata.generation}')
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for="jsonpath={.status.execution.intent.generation}=$GENERATION" --timeout=300s
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.phase}'=Waiting --timeout=300s
WORKFLOW=$(kubectl -n platform-system get iacstack "policy-example-$ENGINE" -o jsonpath='{.status.execution.workflow}')
python3 - "$WORKFLOW" <<'PY'
import json, subprocess, sys, time
deadline = time.monotonic() + 300
while time.monotonic() < deadline:
    workflow = json.loads(subprocess.check_output([
        "kubectl", "-n", "argo-workflows", "get", "workflow", sys.argv[1], "-o", "json"]))
    if any(node.get("templateName") == "review" and node.get("type") == "Suspend"
           and node.get("phase") == "Running"
           for node in workflow.get("status", {}).get("nodes", {}).values()):
        break
    time.sleep(2)
else:
    raise SystemExit("The review node did not become ready; inspect status before continuing.")
PY
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
kubectl iacstack steps "policy-example-$ENGINE" -n platform-system
kubectl iacstack logs "policy-example-$ENGINE" -n platform-system --step evaluate-policy
```

The policy step prints only the decision and findings summary. The full plan stays in the workflow's private workspace. While the `review` node is suspended, the ConfigMap remains unchanged.

The UI guide’s `argo-workflow-viewer` identity is **read-only and cannot approve**. UI approval requires a laboratory identity already authorized to update this Workflow. The CLI route below uses the dedicated kubeconfig exported by setup. Keep the viewer’s permissions unchanged.

Open the [Argo UI]({{< relref "/docs/operations/argo-ui" >}}), select `review`, set `approval` to **Approve**, then resume. Or use an authorized Argo CLI:

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack "policy-example-$ENGINE" -o jsonpath='{.status.execution.workflow}')
argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector displayName=review --output-parameter approval=Approve
argo -n argo-workflows resume "$WORKFLOW" --node-field-selector displayName=review
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.reason}'=Verified --timeout=300s
```

Choose **Reject** instead to finish Blocked without apply. On that path, use `approval=Reject` and wait for `--for=jsonpath='{.status.execution.phase}'=Blocked` instead of waiting for Verified. Resuming without an explicit Approve also uses Reject; the gate expires after 30 minutes. This example uses **native Argo approval**. `kubectl iacstack approve` is for the separate managed-approval profile, described in the security guide. Approval does not replace the technical authorization/claim immediately before mutation.

## 5. See a policy denial

Remove the required owner from the desired configuration:

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "policy-example-$ENGINE" \
  --type merge -p '{"spec":{"inputs":{"owner":""}}}' -o jsonpath='{.metadata.generation}')
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for="jsonpath={.status.execution.intent.generation}=$GENERATION" --timeout=300s
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.phase}'=Blocked --timeout=300s
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
```

Gate returns Deny, the workflow records Blocked, and the existing ConfigMap is untouched. A denial is not converted to a review request. Restore `owner: platform-team` when you want a new valid intention.

{{< policy-gate-file "policies/policy-gate.yaml" >}}
{{< policy-gate-file "policies/owner.rego" >}}
{{< policy-gate-file "policies/deploy.rego" >}}

The rule is a small team policy about ownership, not a complete security framework. Replace it deliberately when adapting your own module and checks.

## 6. Finish and adapt

```bash
bash kind-example.sh down "$RUN"
```

This removes only this example's Kind cluster. Local runner images/downloads are retained as cache. For your own runtime, start with the full [Helm alias configuration]({{< site-asset "examples/policy-gate/controller-values.yaml" >}}), [RBAC]({{< site-asset "examples/policy-gate/rbac.yaml" >}}) and scripts in the download. Preserve the [execution outputs]({{< relref "/docs/reference/execution-contract" >}}); customize the source, state, target and policy in your workflow.

{{< policy-gate-validation >}}

Next: [Keeping your workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}) — immutable review evidence, exact plan identity, least privilege and managed approval.

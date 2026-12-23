---
title: Build a pipeline from scratch
description: Build and execute a multi-step WorkflowTemplate.
weight: 80
---

Begin with the working quickstart. The [WorkflowTemplate and RBAC]({{< site-asset "examples/consumer/workflow.yaml" >}}) implements the steps below. The snippets explain each part, not separate manifests to apply.

## 1. Declare the entrypoint and identity

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: iacstack-governed-lab
  namespace: argo-workflows
spec:
  entrypoint: pipeline
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
```

The controller fills the intent. Configure the runner's Kubernetes task-result permissions; authorization adds get on IaCStack and patch on status for the claim. Configure target/backend access separately through the relevant provider identity. See [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}). The lab restricts this to three named stacks; production also needs claim-only admission enforcement.

## 2. Design stages
| Step | Responsibility | Contract |
| --- | --- | --- |
| plan | Validate intent, resolve Git and binding, init, validate, save plan | resolve and plan token |
| policy | OPA evaluates a small plan-derived document | Argo step result |
| progress | Report whether approval is needed | execution-progress |
| approval | Optional suspend, Reject default | Argo supplied output |
| authorize | Policy decision, request token or terminal result | authorization-request/result |
| apply | Verify token, claim, apply saved plan, verify | claim and Verified |

## 3. Choose the image per step

Use an official runner via script.image or container.image, or [your own runner]({{< relref "/docs/tutorials/custom-runner" >}}) with the CLI. Pass INTENT and WORKFLOW to CLI steps. OPA uses a separate image and mounted policy. Stage names and tooling are yours to define.

## 4. Resolve and transport
Validate repository/path and existing binding, honor pinnedReference, resolve an immutable commit, then publish the CLI output:

```yaml
outputs:
  parameters:
    - name: execution-binding
      globalName: execution-binding
      valueFrom:
        path: /tmp/resolved-source
```

The example saves workspace and binary plan on a per-workflow PVC. The token binds plan hash, revision, binding, intent hash and engine. OPA reads a small decision document, not the state. See [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

## 5. Approval is not authorization

```bash
iacstack authorization request --token "$TOKEN"
# Complete request step and publish the global output.
# In a separate apply step, verify saved plan and context:
iacstack authorization claim --token "$TOKEN" --timeout 30s
# Apply the verified saved plan and verify the outcome.
```

Use distinct request and mutation steps. No-change apply reports NoChanges; denial or rejection reports Blocked; failures fail the step. Verified requires actual verification. See [Execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}).

## 6. Register and test

The [complete Helm values]({{< site-asset "examples/consumer/controller-values.yaml" >}}) register the alias and map all signals. Three stack manifests exercise policy decisions with the same workflow. To register the alias and test an intent, follow [Create a WorkflowTemplate]({{< relref "/docs/tutorials/create-workflow" >}}). Compare policy outcomes in the [OPA labs]({{< relref "/docs/labs" >}}). Production requires stronger workspace integrity, provenance, target validation, locking and admission rules than this educational lab.

Next: [Migrate GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}).

- [Add IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): learn Plan → Gate → apply, review or deny; [harden your workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) separately.

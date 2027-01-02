---
title: Build a pipeline from scratch
description: Build and execute a multi-step WorkflowTemplate.
keywords: ["OPA", "Open Policy Agent"]
weight: 80
---

For a reusable Git checkout on Argo or Tekton, follow [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}). This guide studies the advanced `governed-lab` profile with OpenTofu, OPA policy and scripts mounted by Kustomize.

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

With `ControllerClaimV1`, allow `get` on `iacstacks` and `create` on `iacstackclaims` in the stack namespace. Grant Argo task result permissions in the execution namespace. Configure backend and target access separately. The older `LegacyPatch` protocol uses `patch` on `iacstacks/status`. [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}).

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

Set `container.image` to [your own image]({{< relref "/docs/tutorials/custom-runner" >}}) or a reference runner. Mount scripts as files. Pass `INTENT` and `WORKFLOW` to the execution CLI and `IACSTACK_WORKFLOW_UID` to the claim step. The OPA step uses a separate image and reads the mounted policy.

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

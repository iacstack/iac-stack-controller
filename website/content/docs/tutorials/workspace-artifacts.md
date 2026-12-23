---
title: Workspace and artifacts
description: Transport plans between isolated workflow Pods.
weight: 90
---

A new Argo Pod does not inherit the previous Pod's files or environment. The controller transports small execution signals, not plans, state or workspaces.

| Transport | Use |
| --- | --- |
| emptyDir | Containers in the same Pod only |
| Per-workflow PVC | Sequential steps at identical paths; needs dynamic storage |
| Private Argo artifact repository | Cross-Pod transport and retained evidence; configure repository and identity |
| Existing external store | Workflow owns download, verification and access |

The [example pipeline template]({{< site-asset "examples/consumer/workflow.yaml" >}}) uses a PVC mounted at /workspace and volumeClaimGC. The IaC state remains in the Kubernetes backend. For environments that use object storage, configure a private Argo artifact repository separately from the IaC state backend. Choose a driver compatible with your environment; avoid sharing a writable workspace across unrelated executions. See [RBAC and artifact access]({{< relref "/docs/operations/rbac-identity" >}}).

```yaml
volumeClaimTemplates:
  - metadata:
      name: workspace
    spec:
      accessModes: [ReadWriteOnce]
      resources:
        requests:
          storage: 1Gi
```

For an already configured private artifact repository supported by Argo, declare an output and matching input artifact:

```yaml
# Plan template
outputs:
  artifacts:
    - name: saved-plan
      path: /workspace/change.plan
# Subsequent steps task passes:
# arguments.artifacts[0].name: saved-plan
# arguments.artifacts[0].from: "{{steps.plan.outputs.artifacts.saved-plan}}"
```

The consuming template declares an input artifact with the same name and desired destination path. The [governed development fixture](https://github.com/iacstack/iac-stack-controller/tree/main/tests/e2e/fixtures/governed) shows the full workspace transport via artifacts.

Keep the exact reviewed binary plan, revision, provider lock file, backend binding, inputs and engine. Verify plan and workspace integrity and revalidate target/state before mutation. Never silently re-plan and apply after approval. Backend locking remains required. Restrict access, encrypt artifacts, scope keys and retention, and clean temporary workspaces. Plans may contain sensitive data; do not put them into status, parameters or public logs. The controller does not provision storage or artifact repositories.

[Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Execution CLI reference]({{< relref "/docs/reference/execution-cli" >}})

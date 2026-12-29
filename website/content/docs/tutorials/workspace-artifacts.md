---
title: Workspace and artifacts
description: Transport plans between isolated workflow Pods.
weight: 90
---

Sharing code between Pods requires explicit storage. In the [reference examples]({{< relref "/docs/tutorials/create-workflow" >}}), the runner fetches the platform scripts once per execution. The intent selects a project checked out into a separate directory.

| Content | Argo Workflows | Tekton Pipelines |
| --- | --- | --- |
| Scripts and project code | Temporary PVC per Workflow | Workspace `work` on a PVC per PipelineRun |
| Terraform binary plan | `/workspace/change.plan` | `/workspace/work/change.plan` |
| Review text | `plan-review-text` artifact in the Workflow | Immutable `review-<PipelineRun>` Secret |
| Execution signals | Global parameters | TaskRun results |
| Approval | `suspend` | Gate CustomRun |
| Terraform state | PVC on Kind or S3 on EKS | PVC on Kind or S3 on EKS |
| Ansible site content | `ansible-site` PVC | `ansible-site` PVC |

The sample adapters limit the preview to fewer than 12,000 characters on Argo and at most 512 KiB on Tekton. Publish only the necessary summary. Workflow or Secret readers can see the text. For larger plans, reduce the example scope or implement a sanitized preview bound to the full change. Never silently truncate a plan.

## Choose storage

Use `emptyDir` within one Pod. Across Pods, share a PVC or transfer files through a private artifact repository. Preserve the revision, approved plan and lock files. Revalidate the target before writing. An Ansible approval covers the check summary and requires a fresh check. Terraform applies the saved binary plan.

The temporary PVC can be removed after completion. Keep state and backups separate. Define retention for Workflows and review Secrets and verify UIDs before removal. The workflow and platform own storage.

[CLI]({{< relref "/docs/reference/execution-cli" >}}) · [RBAC]({{< relref "/docs/operations/rbac-identity" >}})

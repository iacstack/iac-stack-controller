---
title: Approval and permissions
description: Separate the request, the review decision, and permission to execute.
weight: 6
---

Creating an `IaCStack` or requesting reconciliation never grants approval. The workflow defines whether to apply directly, apply only if policy allows it, or wait for a person. A schedule or an external request cannot bypass that decision.

**In v0.9.1**, `Approved` means the decision was accepted. If delivery is still pending, wait rather than approving again. `Awaiting authorization` means the workflow still needs technical permission to change the resource. [Check the decision and the outcome separately]({{< relref "/docs/reference/operator-cli#operational-status" >}}).

| Mode | Who decides and where |
| --- | --- |
| Native Argo approval | The workflow stops at an Argo pause step (`suspend`). This is separate from the IaCStack's `spec.suspend`, which prevents new runs. An authorized operator resumes it through the Argo UI or Argo CLI. The UI is not required, but permission to operate that Workflow is. |
| Managed approval (opt-in) | The `IaCStackApproval` decision covers one saved plan and attempt. Review the preview with `kubectl iacstack plan` before approving or rejecting. The reviewer needs access to the bound evidence. |
| Policy or direct apply | The workflow uses its configured policy gate or runs without human approval. Policy denial is not a pending approval and does not authorize apply. |

In the v0.8.5 manual approval guides Argo publishes review text in the Workflow. External artifacts may require HTTPS access and an Argo token. With [Tekton]({{< relref "/docs/reference/tekton-roles" >}}) the reader verifies the specific Secret and the CustomRun receives the same decision. A RequireApproval signal blocks apply if the gate is skipped. Require the technical claim before writing infrastructure.

For managed approval, give requesters only the stack or reconcile-request permissions they need. Give designated approvers read access to the stack and `create` on `iacstackapprovals.iacstack.io` in that namespace, not write access to Workflows or stack status. Use separate namespaces for separate approval groups. Reviewing logs or artifacts has its own permissions. See [RBAC, identity and permissions]({{< relref "/docs/operations/rbac-identity" >}}) for the distinction between Kubernetes identities and provider/storage access. [See the managed approval setup and review commands](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it).

A PR review can govern what reaches Git; it does not approve an active execution. There is no built-in Slack or PR approval integration. To understand whether a run is waiting on approval, start with [stack diagnostics]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

**Next step:** [Try a native approval flow in a local lab]({{< relref "/docs/kind-labs" >}}).

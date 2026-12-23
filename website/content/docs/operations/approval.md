---
title: Approval and permissions
description: Separate the request, the review decision, and permission to execute.
weight: 6
---

Creating an `IaCStack` or requesting reconciliation never grants approval. The workflow defines whether to apply directly, apply only if policy allows it, or wait for a person. A schedule or an external request cannot bypass that decision.

| Mode | Who decides and where |
| --- | --- |
| Native Argo approval | The workflow stops at an Argo pause step (`suspend`). This is separate from the IaCStack's `spec.suspend`, which prevents new runs. An authorized operator resumes it through the Argo UI or Argo CLI. The UI is not required, but permission to operate that Workflow is. |
| Managed approval (opt-in) | The configured workflow waits for a decision on the specific saved plan. Submit it through Kubernetes, for example from the terminal. Submitting the decision does not require write access to the Workflow or access to the Argo UI. To review the plan, open the saved report through Argo. The report can live in a private artifact repository supported by Argo; the configured Argo Server reader identity can retrieve it without giving reviewers direct storage credentials. |
| Policy or direct apply | The workflow uses its configured policy gate or runs without human approval. Policy denial is not a pending approval and does not authorize apply. |

For managed approval, give requesters only the stack or reconcile-request permissions they need. Give designated approvers read access to the stack and `create` on `iacstackapprovals.iacstack.io` in that namespace, not write access to Workflows or stack status. Use separate namespaces for separate approval groups. Reviewing logs or artifacts has its own permissions. See [RBAC, identity and permissions]({{< relref "/docs/operations/rbac-identity" >}}) for the distinction between Kubernetes identities and provider/storage access. [See the managed approval setup and review commands](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it).

A PR review can govern what reaches Git; it does not approve an active execution. There is no built-in Slack or PR approval integration. To understand whether a run is waiting on approval, start with [stack diagnostics]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

**Next step:** [Try a native approval flow in a local lab]({{< relref "/docs/kind-labs" >}}).

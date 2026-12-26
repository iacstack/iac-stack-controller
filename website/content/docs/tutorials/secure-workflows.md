---
title: Keeping your workflows secure
linkTitle: Workflow security
description: Add immutable review evidence, bound approvals and scoped permissions when adapting a workflow.
weight: 36
---

The [Policy Gate learning workflow]({{< relref "/docs/tutorials/policy-gate" >}}) makes the decision path easy to see. A team workflow also needs to establish **what was reviewed, who may decide, and which exact change may execute**. Keep those controls in the trusted workflow, independently of the Controller and Gate binaries.

## Keep the plan and its identity together

Save one binary plan; derive its full JSON with `terraform show -json` or `tofu show -json`. Evaluate that JSON and apply that binary. A fresh plan after approval is a new review, even when its text looks similar.

Bind at least the binary/JSON digests, stack UID, intent hash, Workflow UID, immutable source revision, engine/version, backend/target identity, provider lockfile and policies/context. Check the binding before requesting technical authorization and again immediately before the claim. Keep backend locking enabled. Never log a full plan, state, credentials or a signed URL.

Gate's exit 0 means evaluation completed; Deny and RequireApproval are still possible. Parse the structured action, verify the evaluated plan digest and reject missing/invalid reports. There must be no direct-apply fallback.

## Make the review authoritative and immutable

A unique S3 key or a digest alone does not prevent replacement of a review artifact. Choose an append-only store with appropriate controls, or an immutable Kubernetes record in a dedicated evidence namespace.

The reinforced reference uses one `ConfigMap` with `immutable: true` per Workflow UID. It contains the sanitized review JSON and a manifest of file digests. The runner can **create/get**, but cannot update, patch or delete evidence. Review readers have a separate get permission. Platform administrators and the control plane remain trusted; deletion under an approved retention policy is an administrative operation.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: review-WORKFLOW-UID
  namespace: workflow-evidence
immutable: true
data:
  review.json: |
    {"schema":"rfc001-review/v1","workflowUID":"WORKFLOW-UID"}
  binding.sha256: |
    # The real record contains the required file digests, not this illustration.
```

This fragment illustrates the storage mechanism; it is not a complete review record to apply. The full record must carry the identities and bindings above. In the reinforced profile, the Plan ID binds the manifest **and the record's Kubernetes UID**. Deleting and recreating the same name changes the identity. The reader and the apply step verify the exact JSON, UID and Plan ID against the current attempt. A missing, recreated, mismatched or unapprovable record blocks execution.

An Argo artifact may remain a convenient copy. It is not the authority unless the reader verifies it against the immutable record. Publish a terminal receipt linked to the same review digest, plan, Workflow UID and any accepted approval. Keep partial evidence when interrupted; never manufacture a Verified result.


The reinforced profile also writes the terminal receipt into a second immutable ConfigMap before publishing the result. Preserve that record’s UID and review binding in status; collection must verify both records. This survives loss of the artifact-store copy, but is not an off-cluster backup or protection against losing etcd.

## Separate viewing, approval and execution

Use managed approval when an operator should decide without editing Workflows:

1. Publish the review before the pause.
2. Request approval of that exact Plan ID and pass the unchanged request envelope into one matching Suspend node.
3. Read and verify the authoritative review using the current stack snapshot.
4. Create `IaCStackApproval` with the reviewed Plan ID.
5. Request technical authorization, obtain the matching claim, then apply the saved plan.

See [managed approval](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) and the [execution contract]({{< relref "/docs/reference/execution-contract" >}}). Native Argo resume is not managed approval. Approval may expire or become stale when the plan/attempt changes.

| Identity | Minimum responsibility |
| --- | --- |
| Status reader | Read the relevant stacks, without automatic Workflow/report access |
| Review reader | Read the relevant report/immutable evidence, without backend credentials or approval rights |
| Approver | Read stacks and create approvals only in the authorized stack namespace; no Workflow or status write |
| Trusted runner | Target/backend permissions, execution transport and the required claim access; evidence create/get only |
| Platform administrator | Workflow/image/policy configuration, admission, retention and recovery |

For Argo client authentication with S3 artifacts, configure the Server/executor backend identity so a review reader does not need to read its credential Secret. SDK credentials in the reference's local test store are not a production IAM design. Protect the backend and network independently of the Argo route.

## Define the trust boundary explicitly

The runner and the workflow are trusted platform code with target credentials. RBAC granting `patch` on stack status is not a claim-only admission rule. Use appropriate admission controls for your installation, protect Workflow creation/output edits and do not run untrusted pipeline code with these credentials. A policy decision cannot compensate for a compromised executor.

Use namespace boundaries for approval groups, scope resource names where possible and test the denied requests. Protect source provenance, images, context and policy configuration from application-controlled overrides. A real authenticated audit source is required before attributing approval to a person; the approval CR alone does not prove a human username.

## Prove recovery and cleanup in your environment

Exercise rejection, Deny, technical failure, no-op, altered plan, stale attempt, forbidden reads/decisions and interruption. Observe the real resource as well as status. An observation marker must not become an accidental lock that hides duplicate execution.

An interrupted apply may require investigation of Pods, state/lock and the external target before retry. A Controller restart test does not prove recovery from every engine/node/backend failure or exactly-once changes to an external system. Destroy only resources owned by the run; preserve state until the managed resources are gone, and record retained evidence/cache explicitly.

The detailed qualification record and scope for the reinforced RFC-001 profile are maintained in the [technical RFC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/rfc-001-iac-policy-gate-integration.md). The short learning example is deliberately a separate level. Neither local ConfigMap validation nor an offline AWS rule evaluation is AWS qualification.

## Individual operations {#individual-operations}

The [OnDemand example]({{< relref "/docs/tutorials/ondemand-day2" >}}) saves an action context for a real enrolled local target. When adapting it, keep inputs as data, validate actual domain/enrollment and target UID, and bind the saved action plus target identity to the authorization token. Recheck immediately before claim and use target UID/resourceVersion preconditions at the write. A regex-valid identifier is not permission to operate on that resource.

Use an authorization-enabled integration and compatible runner. Pass `IACSTACK_WORKFLOW_UID` from Argo `{{workflow.uid}}`. Preserve request UID, base/effective intent digests and frozen inputs across retry. A new request is a new operation; Submitted/Pending is neither business approval nor technical authorization. Retain the existing policy/human approval path when required, before authorization and mutation.

Keep request creation with maintainers until effective target authorization is installed and tested. Kubernetes create with resourceNames cannot restrict the stackRef of a new record. Do not distribute a generic requester Role as per-Stack authorization. Separate requester, approver, status-reader and runner permissions; client-declared actors are not authenticated attribution.

In the v0.8 candidate, validate every nested key and value in [JSON inputs]({{< relref "/docs/reference/execution-contract#json-files" >}}). Reject unexpected fields before mapping data to tool variables. Never expand data into shell code or arbitrary command flags. Use a separate, trusted channel for secrets.

No credential, backend, revision, workflow, policy or destructive-operation inputs may be exposed as overrides. Allowlist rules constrain only declared values; the trusted workflow validates their meaning. Bound status/metrics to identities without exposing raw values. Individual success describes that operation, not global convergence.

Retain records until the known operation has closed. Deletion is not instantaneous revocation after claim, and recreating the same name ends the earlier record's dedup lifetime. Investigate missing/replaced Workflow bindings and unknown closure before GC/retry; do not interpret Blocked alone as safe cleanup. See [queue/retention limits]({{< relref "/docs/reference/run-requests#queue-and-retention" >}}).

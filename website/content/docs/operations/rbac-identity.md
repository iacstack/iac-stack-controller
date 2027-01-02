---
title: RBAC, identity and permissions
linkTitle: RBAC and identity
description: Separate Kubernetes permissions, workflow identities and access to infrastructure and artifacts.
keywords: ["governance", "access control"]
weight: 5
---

IaC Stack runs on Kubernetes and coordinates registered workflows. It does not require cloud credentials to reconcile an IaCStack. The workflow needs the identity and permissions for the infrastructure it manages, regardless of where the cluster is hosted.

## Quickstart permissions {#quickstarts}

| Layer | Runner access |
| --- | --- |
| Contract | `get` on `iacstacks` and `create` on `iacstackclaims`. Each engine has a separate ClusterRoleBinding so teams can choose the stack namespace. |
| Argo | `create` and `patch` on `workflowtaskresults` in `argo`. |
| Tekton | `create` review Secrets in `tekton`. Grant access to read the review to the reviewer. |
| Target | On Kind with Terraform, the Role in `iacstack-quickstart` covers Deployments, ConfigMaps, Services and reads of supporting objects. On Kind with Ansible, the target is a PVC. On EKS, Pod Identity controls S3 and other AWS access. |

Changing intent reuses those permissions. Adjust the Role and its binding for another resource type or target namespace. In production, use RoleBindings to grant the ClusterRole in authorized namespaces and restrict creation of stacks, pods and workflows. Advanced OPA and adoption profiles may guard named targets.

## One flow, two permission boundaries

```text
IaCStack (spec.workflowRef.name)
  → authorized alias or profile → WorkflowTemplate or Pipeline
  → runner Pod (Kubernetes ServiceAccount)
       ├─ Kubernetes API → Kubernetes RBAC
       └─ workload identity / provider authentication
            → state backend + infrastructure APIs
```

The ServiceAccount identifies the Pod, not the person who requested the stack. Kubernetes RBAC determines which Kubernetes API operations are allowed. An external provider has its own identity and permissions. One does not grant the other.

| Boundary | What it controls | Who configures it |
| --- | --- | --- |
| Kubernetes RBAC | Resources, namespaces and verbs in the Kubernetes API | Kubernetes/platform administrator |
| Workload identity or other provider authentication | How the runner obtains credentials for the external API | Platform/cloud identity administrator |
| Provider permissions | Which state keys, locks, resources or artifact locations the identity can access | Owner of the provider account or service |

A valid token authenticates an identity; authorization still depends on its permissions. The workflow should verify the intended target and backend before making changes.

With namespace profiles restrict who can create Workflows, PipelineRuns, children or pods and who can update status. Enforce allowed names, sources, images and inputs through external admission. Review helpers, hooks and external references as well. The [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) identify producers. A claim binds the attempt to a PipelineRun without authenticating a specific task. Reviewers need `get` on the exact Secret. Do not grant Secret listing.

## 1. Separate the identities

| Identity | Responsibility |
| --- | --- |
| IaC Stack Controller ServiceAccount | Observe IaCStack objects and coordinate their execution using the Kubernetes API. The Helm chart supplies its RBAC. It does not require the runner's cloud privileges. |
| Argo workflow-controller ServiceAccount | Manage Workflow resources and Pods according to Argo's installed scope. This is not the workflow's infrastructure identity. |
| Runner ServiceAccount | Report Argo task results; read or claim its stack when required by the contract; access the target, state and artifacts only as needed for its workflow. |
| Argo Server | Serve the authorized view of Workflows and their review artifacts. Configure its Kubernetes/API access and private artifact reader identity according to the Argo authentication and repository configuration. It need not be a cloud provisioner. |
| Requester / approver / reviewer | Human or automation identity with only the relevant stack/request, managed approval or read-only diagnostic permissions. |

A broad controller watch scope does not grant permissions to the runner. For a fixed workflow namespace, install the ServiceAccount and relevant RBAC in that scope; for a stack-local alias, use the stack's namespace. Cross-namespace access, where needed, must be explicitly granted in the target namespace.

## 2. Register a workflow identity

The platform registers the workflow alias and its ServiceAccount. For example:

```yaml
# Fragment of the controller values (keep the rest of the alias contract).
workflows:
  - name: governed
    namespace: argo-workflows
    templateRef:
      name: terraform-governed
    serviceAccountName: terraform-runner
```

The existing WorkflowTemplate and actual Pods must use the intended identity, and the integration's full input/output mapping must match. The squad selects the registered alias in `spec.workflowRef.name` rather than choosing an arbitrary cloud role. See [create a workflow]({{< relref "/docs/tutorials/create-workflow" >}}).

For a minimal Kubernetes example, an executor reporting task results in its own namespace can use the following ServiceAccount, Role and RoleBinding. This does **not** give it target, backend, claim, or cloud access. Review the namespace and permissions before applying.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: terraform-runner
  namespace: argo-workflows
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: terraform-runner-task-results
  namespace: argo-workflows
rules:
  - apiGroups: ["argoproj.io"]
    resources: ["workflowtaskresults"]
    verbs: ["create", "patch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: terraform-runner-task-results
  namespace: argo-workflows
subjects:
  - kind: ServiceAccount
    name: terraform-runner
    namespace: argo-workflows
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: terraform-runner-task-results
```

Add only the permissions required by the workflow:

- With `ControllerClaimV1`, grant the trusted runner `get` on the target IaCStack and `create` on `iacstackclaims` in the stack namespace. The controller records the claim in status. The runner waits for the matching UID and grant before mutation. Only the older `LegacyPatch` protocol requires a status patch, restricted by admission to the permitted identity and claim. Keep engine, infrastructure and backend permissions separate. Never give operational clients status write access.
- Managed approval: the designated approver needs stack read and `create` on `iacstackapprovals.iacstack.io` in the authorized namespace. No workflow or stack status write permission for approvers. Separate approval groups by namespace or an effective additional authorization boundary.
- Reconciliation and individual requests have distinct permissions; a requester cannot automatically approve or operate arbitrary targets. See [triggers]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [individual run requests]({{< relref "/docs/reference/run-requests" >}}).
- Logs, workflow inspection and retained artifacts have separate read permissions. Read access should not imply approval or execution rights.

Do not share the cluster-admin or controller ServiceAccount with runners. Keep runner identities scoped to trusted workflows or trust boundaries. See [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) and [Argo workflow service accounts](https://argo-workflows.readthedocs.io/en/latest/service-accounts/).

## 3. Authenticate the runner to cloud APIs

Use workload identity when the cluster, destination and toolchain support it. In a federation-based setup, a projected Kubernetes ServiceAccount token proves the workload identity to a trusted external identity service; the federation or provider mechanism supplies short-lived credentials. Depending on the platform, an agent or metadata service may deliver them instead. The runner uses the provider's supported SDK, CLI or IaC provider credential chain. The IaC Stack Controller neither creates this association nor exchanges tokens for the runner.

The following are provider-specific examples of the same pattern, not additional dependencies or IaC Stack installation steps:

| Provider and environment | Identity mechanism | Official setup |
| --- | --- | --- |
| AWS / EKS | EKS Pod Identity associates a cluster, namespace and Kubernetes ServiceAccount with an IAM role; IRSA is another supported AWS mechanism. | [Pod Identity association](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html), [IRSA and Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html) |
| Azure / AKS | Microsoft Entra Workload ID uses a federated credential for the workload; annotate the ServiceAccount as documented and include `azure.workload.identity/use: "true"` on the actual workflow Pods. | [Microsoft Entra Workload ID](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview) |
| Google Cloud / GKE | Workload Identity Federation for GKE grants IAM access to the Kubernetes workload principal, or optionally uses IAM service account impersonation. | [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) |
| Kubernetes outside GKE → Google Cloud | IAM Workload Identity Federation with Kubernetes and a trusted OIDC issuer. | [Federation with Kubernetes](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-kubernetes) |

Choose the mechanism for your actual cluster and target; check the provider prerequisites and compatibility rather than assuming configurations are interchangeable. If federation is unavailable for a necessary tool, use your platform's approved secret manager or referenced Secret; never put credentials in stack inputs, Git, status, logs or runner images. Workload identity is not the same as pulling a private image; configure registry access separately when needed.

Verify with a read-only identity check *from the runner Pod* using the provider's approved tooling, then verify access to the expected backend and target. Use least privilege and keep the backend, key, locking and target bound to the intended environment. Kubernetes RBAC validation alone is not proof that the cloud identity works.

## 4. Protect state, workspace and review artifacts

The state backend belongs to the IaC engine and platform. The workflow's state access must include only the intended location and required lock operations. A namespace does not isolate Terraform state by itself.

- **Workspace and saved plan:** transfer between steps using an isolated per-workflow workspace or a private artifact repository configured in Argo. Preserve the exact reviewed plan and verify its integrity before apply.
- **Review artifacts:** store approved HTML/text/JSON reports in the configured private repository (for example, Amazon S3 or compatible storage, Azure Blob Storage, or Google Cloud Storage, where supported by the installed Argo artifact driver). Authorize the runner to publish only its artifacts and the reader identity to access only entitled reports. Argo Server may retrieve and stream them using its configured identity; reviewer access must remain restricted by Argo authentication/RBAC and repository configuration. Reviewers need not receive cloud credentials or access to state.
- **Secrets and retention:** avoid publishing binary plans, tokens, sensitive inputs, state or credentials as review reports or public links. Encrypt storage, restrict keys/prefixes, access and retention. The controller does not provision or manage either state or artifact storage.

See [Argo artifact repository configuration](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/), [workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}), [approval permissions]({{< relref "/docs/operations/approval" >}}), and [keep workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}).

## Before your first run

1. Confirm the Kubernetes context, namespaces, compatible installed versions and registered workflow alias.
2. Confirm the workflow uses the dedicated ServiceAccount and can report task results and claim when enabled.
3. Validate workload identity, backend and target access independently in a sandbox.
4. Check that request, approval and review permissions are distinct. Attempt a forbidden operation using a test identity to validate the boundary.
5. Use the appropriate [installation guide]({{< relref "/docs/getting-started/helm" >}}) and [workflow guide]({{< relref "/docs/tutorials/create-workflow" >}}).

## Check EKS runner access

In the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}), check the Pod Identity association for the selected engine namespace and ServiceAccount. Verify S3 state prefix access, Terraform lock acquisition and release, the private sample bucket and optional SQS queue permissions. The optional Power User role is broad and intended for a sandbox only. Reviewers use their Kubernetes identity. Security group and external artifact repository access apply only to labs using those resources.

# Multinamespace controller (v0.3.0 design)

Status: development; these are acceptance requirements, not v0.2.0 capabilities.

## Product contract

- One IaC Stack deployment can reconcile IaCStack objects across the cluster. The v0.3.0 chart defaults to `controller.watchAllNamespaces: true`; `false` scopes to `controller.stackNamespace` (Helm release namespace when unset). Watching all namespaces does not authorize a namespace member to manage another namespace.
- In the domain execution mode, the Workflow and its plan/apply Pods live in the IaCStack's namespace. An Argo Workflows cluster installation can serve these namespaces from a separate platform deployment. In a restricted Argo installation, the execution namespace must be in its coverage.
- Workflow alias, template and ServiceAccount stay under platform configuration, never arbitrary fields selected by the stack author. A namespace-local WorkflowTemplate and ServiceAccount must be bootstrapped by the platform team with its approved permissions. Namespace isolation assumes Kubernetes RBAC and admission protect template editing, ServiceAccounts and execution credentials. Do not grant tenant roles permissions on controller status, arbitrary Workflow creation, or platform credentials.
- Preserve a fixed Workflow namespace configuration for legacy/platform-managed integrations. Distinguish where the controller watches from where a given integration executes. Namespace placement and ServiceAccount binding for an in-flight attempt must not be silently changed on upgrade; migration must either keep the old integration or surface an actionable block without creating a replacement attempt.
- Dependencies and approval/reconciliation requests stay namespace-local. Use Kubernetes namespace, name and UID when routing workflow and trigger events; validate the concrete execution binding before any cancellation, claim or authorization. Do not expand tenant permissions or cloud credential access merely because controller watch scope expands.
- A global controller requires scoped ClusterRole rules for the resources it actually watches/manages, not cluster-admin. Keep leader election scoped and design its transition so that legacy and new instances never reconcile the same stack concurrently during upgrade. In scoped mode retain namespaced roles. Keep Helm and Kustomize permission contracts equivalent for the modes they expose.

## Execution output aliases

Under `parameters.output`, you can use `executionProgress` instead of `state`, `authorizationRequest` instead of `authorization`, `executionResult` instead of `result`, and `executionBinding` instead of `resolvedSource`. The original keys remain supported. When both keys of a pair are set, they must point to the same Argo output. For example, `executionBinding: resolved-source` retains the existing Argo output name. The input key `intent`, the separate managed approval output `approvalRequest`, authorization defaults, workflow payloads, and persisted attempt snapshots do not change.

## Infrastructure ownership

Namespaces isolate Kubernetes object identities and permissions, not remote Terraform/OpenTofu state or cloud resources. Domains can share a cloud account while owning disjoint states and resources. A shared state lock only serializes access to that state; it does not make two independent controllers or configurations safe owners. Distinct state keys do not protect against both configurations managing the same resource. Document and verify state keys and resource ownership independently of namespace scope.

## Release checks

- Same stack name in two namespaces, with intentionally distinct backend state keys and managed resource identities: independently submit, observe and approve real Argo Workflows, with working local ServiceAccounts; no cross-domain request, approval, dependency resolution or workflow status injection.
- Namespace-restricted install: a stack outside scope stays untouched even if its name matches one inside. Preserve reconciliation by cron and explicit request in both configurations.
- Verify Argo Workflow and Pod namespace, Pod ServiceAccount, and denial of cross-namespace usable permissions. In missing template/identity cases, fail visibly without falling back to a shared identity.
- Test v0.2.0 to v0.3.0 with an active fixed-namespace run, retained state, no duplicate workflow, and a successful follow-up change. Test live RBAC under the actual Helm/Kustomize installation paths and preserve the existing full Kind matrix (both Terraform and OpenTofu).
- Use the existing artifact promotion process. v0.2.0 remains published and unchanged; never republish it with the v0.3.0 behavior.

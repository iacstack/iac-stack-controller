# IaC Stack ecosystem roadmap

> **Adoption first.** This is the unified strategy for IaC Stack Controller, CLI, IaC Policy Gate, Backstage and MCP. The prioritized v0.8.7 design scope below is the maintainer's next release direction, subject to review and qualification. The two broader roadmap tracks describe future opportunities, not release commitments, dates or support claims. The historical roadmap and its detailed acceptance records remain preserved below.

IaC Stack is a contract-oriented Kubernetes controller for infrastructure provisioning and Day-2 operations. It lets engineers bring existing Terraform/OpenTofu modules, Ansible playbooks, scripts and native workflows into governed, observable execution without rewriting their automation. The controller reconciles intent and coordinates lifecycle; the registered workflow and runner own tool-specific execution, policies and verification. The state backend remains independent.

## Guiding decision

- Use published v0.8.5 as the current adoption baseline; preserve the separate 0.8.6 multi-architecture candidate and qualify it through its own process. Prioritize the v0.8.7 contract refinement described below. Reference recipes and educational work may develop independently without changing a frozen candidate.
- Explore the adoption potential of that contract before expanding the controller. Learn from real installation and integration obstacles. Prefer changes to examples, documentation, runners, CLI and clients wherever they solve the problem.
- Evaluate adoption evidence and the prioritized contract refinement before proceeding toward stable 1.0. Stability, compatibility, usability and reproducible qualification take precedence over feature count.
- Product opportunities are unscheduled and generally intended for consideration after stability is established. **Intelligent Planning & Drift** is the sole strategic initiative worth evaluating for earlier delivery if concrete adoption evidence justifies it; it is not a release gate. All other opportunities require their own prioritization and review.
- Keep the ecosystem modular, preserve the execution contract and existing governance, and distinguish observed results from unknown or unverified behavior. No change of roadmap priority changes authorization, policy or qualification requirements.

## Next release priority — v0.8.7: Contract Refinement & API Readiness

**Maintainer direction (2026-12-28):** prioritize a contract and adoption refinement release with the 0.8.6 multi-architecture publication independently paused. This is the maintainer's scoped development direction, not a shipped capability or a release date. The public compatibility baseline is [v0.8.5](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5). Do not change the paused 0.8.6 candidate or its qualification. Qualify v0.8.7 using the official delivery process available at that time.

**Goal:** simpler human-authored intents, a consistent Kubernetes API, a predictable status, and an additive transition to `iacstack.io/v1beta1`, while preserving the existing orchestration, governance, integration and state ownership model. Adoption remains the guiding strategy.

### A. Source reference and intent ergonomics

- `spec.sourceRef.repository` remains required. Make `sourceRef.path` optional, so omitted or explicitly `.` selects the repository root; an explicit subdirectory selects only that directory. Document the current behavior (0.8.5 requires `path` and rejects `.`) separately from the proposed behavior. Preserve the validation, source/target restrictions, effective revision pinning and workspace boundaries.
- The Designer must determine a canonical root representation across CRD defaulting, reconciliation, intent serialization, registered workflow/runner, CLI and clients. Do not assume Kubernetes defaulting alone makes an existing workflow understand a new value. Preserve canonical explicit non-root paths and legacy behavior. Omitted and explicit root should agree for an otherwise identical intent; editing a CR may change its generation and must not reuse approvals or execution identity belonging to a different revision or target.
- A selected Git directory is not necessarily a runnable Terraform root configuration. Use pinned, runnable upstream VPC and EC2 examples where inputs, outputs, provider/backend settings and prerequisites fit. If an example needs a separate composition entry point, explain the distinction; do not assume selecting the root substitutes for invoking a child module. Do not hard-code VPC, EC2, AWS, or Nginx in a generic workflow.
- Keep existing public field names and types; refine descriptions, defaults, optionality, validation consistency and examples, not the overall model. Review `workflowRef`, typed JSON `inputs`, `outputs`, `inputRefs`, `executionData`, `dependsOn`, `allowedOverrides`, `reconciliation`, `lifecycle` and `suspend`. Preserve optional fields and existing defaults unless the design demonstrates a compatible, necessary correction.
- Distinguish execution intent from runtime evidence: declared public outputs and native JSON input bindings preserve type and provenance. `executionData` is informational, not authorization, policy, input or a trigger. Keep the existing allowlists, bounds, freshness, same-namespace references, and explicit dependency edges. `checkOnOutputChange` is a read-only check when supported, not an implicit Apply. Preserve behavior of RunRequest, CheckRequest, RetryRequest and ReconcileRequest; no new operations.

#### Optional `pipelineRef` alias (maintainer priority, 2026-12-28)

The published [0.8.5 Tekton intention](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/tekton-lab/pvc-stack.yaml) uses:

```yaml
spec:
  workflowRef:
    name: tekton-hello
```

Offer `pipelineRef` as an optional equivalent spelling in the proposed API, for engineers who prefer Tekton terminology:

```yaml
spec:
  pipelineRef:
    name: tekton-hello
```

- Preserve `workflowRef` and the existing optional-default behavior. When either field is present, use the same object shape, name validation and authorized integration lookup. Neither spelling selects or forces an engine: both reference the same registered Argo/Tekton integration. Do not introduce a second registry, routing model or executor.
- Accept **at most one** of `workflowRef` and `pipelineRef`. Reject simultaneous declarations clearly rather than silently prioritizing one (including conflicting or identical names). Omission of both remains valid only where existing default-workflow behavior makes it valid; continue requiring an explicit reference in native-only installations where section H requires it.
- Normalize to one effective canonical workflow reference before validation, authorization, execution identity and intent/wire serialization. Preserve existing `workflowRef` API and execution contract for legacy workflows/clients. The Designer must choose a compatible alpha/beta representation, conversion/defaulting/storage and rollback strategy; no lossy pruning or silent execution target change. Be explicit whether the alias is accepted in both served versions or supported in beta with lossless canonical alpha conversion. If the chosen representation cannot preserve old behavior, revise the design before implementation.
- Test current alpha/beta `workflowRef`, proposed `pipelineRef`, omitted/default, both-present rejection, invalid/missing/unauthorized references, Argo and Tekton resolution, equivalent effective intent and distinct actual generation/attempt identity. Changing spelling must not change the selected engine or effective target; never reuse approval across an actual generation or attempt change solely because two names normalize alike. Exercise upgrade, downgrade/rollback, legacy clients, CLI validation and generated intent examples. Backstage/MCP continue emitting the canonical field unless a separately qualified client chooses the alias. No new required user edits or API operations.

- **Audit every intent ingress and consumer**, not only the CRD: `kubectl iacstack` client/operator commands, CLI intent parsing/get/read, workflow registration/generation, contract validate/test, native and legacy execution decoding, request validation, canonical hashing, structured status/diagnostics, generated OpenAPI/client types, and all reference manifests/scripts that read the field. Ensure a manifest authored with either spelling behaves consistently across install, plan/approval/apply, check, retry, reconciliation and destroy where applicable. CLI must understand and validate the alias (not merely continue generating the canonical spelling). Update help, examples and bilingual docs, showing `pipelineRef` as an optional Tekton-friendly spelling rather than a different engine. Assess MCP and Backstage intent import/read/validation compatibility and coordinate separate client changes if necessary; no product is claimed compatible until tested against its actual release. Outbound generated intents remain `workflowRef` by default. Test both spellings with the same approved registered workflow and exact effective identity; reject duplicates/ambiguity at every entry point. Do not propagate a duplicate field into the existing execution contract or require existing users to change manifests.

Illustrative **proposed** beta intent (requires a compatible registered workflow; module names/inputs are illustrative, not a qualified runnable configuration):

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-server
  namespace: payments-uat
spec:
  sourceRef:
    repository: https://github.com/org/terraform-ec2.git
    version: v1.2.0
    # path: modules/ec2  # optional; omit for root
  workflowRef:
    name: terraform-manual
  inputs:
    instance_type: t3.micro
    environment: uat
  dependsOn:
    - name: network
      checkOnOutputChange: true
  inputRefs:
    subnet_id:
      stack: network
      output: private_subnet_id
  outputs:
    - instance_id
    - private_ip
  executionData:
    - ENVIRONMENT
    - POLICY_RESULT
  allowedOverrides:
    instance_type:
      enum: [t3.micro, t3.small]
  reconciliation:
    mode: Continuous
    driftCheckMode: Reconcile
    driftCheckSchedule:
      cron: '0 2 * * *'
      timeZone: America/Sao_Paulo
    retryPolicy:
      strategy: ExponentialBackoff
      interval: 30s
      maxInterval: 10m
      maxRetries: 3
  lifecycle:
    deletionPolicy: Retain
    destroy: false
  suspend: false
```

A minimal intent should need only the resource identity and source reference, when the platform supplies a compatible default workflow. Native output references continue to require the supported ControllerClaimV1 integration; an arbitrary workflow name does not establish that capability.

### B. Beta API transition and compatibility — mandatory acceptance

- Offer `iacstack.io/v1beta1` for **all seven** CRDs: `IaCStack`, `IaCStackReconcileRequest`, `IaCStackRunRequest`, `IaCStackApproval`, `IaCStackClaim`, `IaCStackRetryRequest`, and `IaCStackCheckRequest`. Preserve the served `v1alpha1` API. Product SemVer and Kubernetes API versions remain independent.
- Expected consumer experience for a compatible existing declaration: change only `apiVersion: iacstack.io/v1alpha1` to `iacstack.io/v1beta1`. Both versions represent the same Kubernetes object, not two objects. An API-version-only round trip must not recreate stacks, duplicate executions, change infrastructure identity, lose status/evidence, or reauthorize a previous approval. A genuine spec/revision/generation change still follows current execution and governance semantics.
- Designer must document served/preferred/storage versions, conversion strategy, round-trip semantics and defaulting for each resource. Evaluate whether identical schemas and native conversion suffice or whether differences need explicit handling. Do not silently prune newer fields or lose the ability to represent an existing resource. In particular, reconcile beta root-path optionality with alpha's previously mandatory path and old components, and define behavior for both directions and mixed versions before implementation.
- Map and preserve active/terminal requests, exact plan/artifact/review evidence, stack/attempt/workflow UIDs, generations, input/output provenance, retries and recorded effective inputs for governed destroy. Do not reinterpret an old grant or initiate an execution solely because an API representation changed.
- Define a reversible storage-version and migration/rollback plan separately; do not change storage merely to advertise beta. Demonstrate upgrade from the released baseline, compatibility of existing API clients and old workflow/runner versions, round trips across both API versions, and rollback including any beta-created objects. If a data shape cannot safely be represented in the earlier release, document and prove the supported rollback boundary rather than promising lossless rollback without evidence.
- Keep existing command aliases, workflow registration, wire contract, RBAC boundaries and approval/claim checks. Preserve existing object kinds, namespace scope, API paths and semantics for legacy clients. Do not bypass the release process or relax controls as part of API promotion.

### C. Status/observability consistency

- Review the public status schema and JSON/CLI presentation together. Make execution state, active attempt and closure, drift observation/pending/converged/unknown, and output/execution-data publication/freshness independently understandable. Maintain `observedGeneration` and explicit unknown/stale semantics.
- Existing 0.8.5 presentation distinguishes execution and drift. Review whether independent condition types better express simultaneous truths; legacy condition interpretation, kubectl columns, JSON consumers and status selectors must remain compatible. Do not infer completed remediation from a historical false condition or from successful process exit alone.
- Preserve public outputs and informational metadata only within their documented bounds and identity/freshness guarantees. Evidence is not a new authorization surface. Review schema, runtime validation, conditions, reason/message vocabulary and documentation across all seven CRDs.
- Align CLI output and API-version selection, Backstage typed intent generation and read views, MCP contract validation/diagnostics and reference workflows. Component-specific code/version changes, if necessary, have their own review and qualification. Do not claim a client supports beta before its actual compatibility is verified.

### D. Documentation and human adoption

- Complete both EN/PT-BR API references, including `outputs`, `inputRefs`, `executionData` and `allowedOverrides` in the main field reference table. Clearly label mandatory fields, exact defaults, optional fields, types, limits, legal combinations and observable output/status examples. Document minimal and complete CRs side by side; teach the simplest correct authoring path first.
- Preserve existing Quickstarts and paths, make beta examples runnable only after qualification and include how existing alpha manifests continue to work or migrate. Keep Terraform/OpenTofu and Ansible generic workflows independent of cloud and module-specific logic, with a pinned runnable Golden Path VPC → EC2 → Ansible (Amazon Linux 2023/SSM, health checks belong in the playbook, not Controller; cloud prerequisites are documented separately).
- Explain product beta API maturity versus stable `v1`; no production/stability guarantee solely from naming. Document explicitly supported legacy clients and any rollback limits. Do not require customers to change their source code, Terraform state or existing workflow solely for this release.

### E. Designer output and release acceptance

1. **Design first:** inventory actual CRDs, API constants, client discovery, validation/defaulting, watches, RBAC, serialization, request/attempt/review binding, registered integrations, all reference docs and existing tests against the verified baseline. Produce compatibility matrix, proposed CRD/OpenAPI and status examples, conversion/storage strategy, migration and rollback notes, scoped implementation plan and test matrix. Present for review before implementation.
2. **Contract tests:** all seven kinds via both served versions, unchanged field names/types/defaults and explicit root/omitted/subdirectory cases, version round trips, same-object identity and lossless representations; invalid inputs/paths continue to be rejected. Test distinct genuinely changed generations and no reuse of prior approvals. Confirm old non-root intent serialization and supported execution identity unchanged.
3. **Lifecycle regression:** existing active plan awaiting approval across upgrade; approved/denied outcomes, suspended/drifting/unknown/ready/failed state, read-only check, on-demand/reconcile/retry requests, retries and governed destroy against previously bound state/inputs, active-execution exclusivity, retained resources and rollback. Verify no writes solely from an API-version conversion; preserve current authorization and evidence. Test mixed supported Controller, CLI and engine versions.
4. **Kind:** Argo and Tekton with Terraform and OpenTofu; representative generic Ansible workflow and verification. Exercise actual packaged install/upgrade and rollback from the released baseline, including legacy alpha and new beta examples. Use reusable test fixtures and record immutable source, package, engine, runtime and evidence.
5. **EKS:** separately qualify the composed runnable VPC → EC2 → Ansible web server against disposable lab resources, outputs/inputRefs and actual readiness, verification and governed cleanup. No EKS/AWS execution without the maintainer's authorized lab scope and cost/cleanup plan. Keep recorded Kind evidence separate from EKS. If a reference cannot yet be qualified, report the actual limitation; no release claim based on a mock.
6. **Release:** normal G1 design/distribution review, G2 acceptance of exact staged artifacts, then promotion without rebuilding according to the existing release process. Include CLI/Helm/images already supported by the prior release, legacy API and client compatibility matrix, release notes, bilingual docs and evidence. Do not alter the frozen 0.8.6 candidate, waive gates or publish before acceptance.

### F. Lean CLI distribution and artifact-specific licensing (maintainer priority, 2026-12-28)

- Start the 0.8.7 development stream independently of the paused 0.8.6 multiarchitecture candidate; use the verified public 0.8.5 behavior as the compatibility baseline and account for the official delivery pipeline when it is available. Do not modify prior archives, tags or historical source licenses.
- Audit the actual contents of all six published kubectl plugin ZIPs. The 0.8.5 packager calls `scripts/collect-licenses.sh` for `./cmd/iacstack`, and the collector currently copies the whole repository `LICENSES/` tree and recursively searches entire dependency module directories. This can pull historical AGPL notices, Docsy assets, Terraform/OpenTofu engine notices and unrelated upstream subtrees into a standalone Go CLI package even when those materials are not distributed in that ZIP. Confirm against the built binary, exact target-specific Go dependency graph and actual linked/embedded assets, rather than deleting by filename or perceived vendor.
- Design a small, consistent archive layout: one executable, project LICENSE/NOTICE, a compact artifact-specific third-party notices collection (consolidated where the applicable terms permit, retaining full required text, attribution, source and patent notices), and only necessary build/provenance metadata. Consider relocating build/provenance metadata outside the user-extracted payload only if integrity and downstream verification remain equivalent. Keep the checksum manifest and Krew compatibility intact. No historical licensing snapshots, unrelated engine/tool/website files or duplicate material in this ZIP unless its actual contents require them. Keep the historical LICENSES files in source control and maintain separate notices for controller images, runners, website and other distributions.
- Use target-specific, reproducible dependency inventory and explicit per-component mapping. Verify whether packages such as Kubernetes OpenAPI and Prometheus are actually linked before classifying any notice as redundant. If any applicable third-party obligation is uncertain, retain the relevant notice pending review; no blanket removal or relicensing, and no removal of a required notice just because the project-owned code is Apache-2.0.
- Update packaging and package-specific tests together; do not weaken archive integrity, verification, source provenance or license checks. Review the current `.github/ci/release-cli.py`, `scripts/collect-licenses.sh`, `tests/licensing/`, Krew manifest and new delivery integration. Avoid introducing a separate release pipeline.
- Compare actual extracted file trees and sizes before/after for all six OS/architecture combinations, record included/excluded notices and reasons, verify no extraneous archive paths or missing required notices, verify checksum and manifest, and test extraction/installation, CLI version and smoke commands on available target architectures. Keep non-executable checks distinct from native runtime tests. A lean archive is accepted only after compliance review of the actual artifact and the normal release qualification process. 

### G. Kubernetes-style CLI operator UX (maintainer priority, 2026-12-28)

**Goal:** enable a platform engineer to discover status, inspect the exact reviewable plan and explicitly approve or reject it using only `kubectl iacstack`, without JSONPath, jq or knowledge of CRD internals. Scope is presentation, usability and backward-compatible CLI interfaces; no new reconciliation, authorization or execution behavior.

- Inventory the current commands, flags, stdout/stderr, exit codes, stable JSON fields, existing fixtures and documented consumers before editing. The released 0.8.5 operator has `status` JSON and current review artifact verification, and the existing `--raw` option is for logs; do not assume plan raw or YAML output already exists. Keep existing scripts, aliases, flags, credentials, namespace selection, and structured serialization compatible.
- Use uppercase table headings (NAME, PHASE, DRIFT, APPROVAL, REASON, AGE), Title Case detail labels (Execution Phase, Review Binding), uppercase acronyms (UID, ID, API, URL, PVC), and existing status values and JSON field names. New structured fields, if essential, follow camelCase and are additive. Align with dynamic tabular widths, indentation and terminal-safe rendering; no color dependency, emoji, fixed spacing, decorative banners, or table wrapping that corrupts values. English operator messages.
- Make human-readable `status NAME -n NAMESPACE` a compact kubectl-get-style row with execution phase, independent drift observation, approval state, reason and age (define AGE as stack creation age; execution age, if provided, must be separately labeled). Display Next Action only if actually actionable, scoped to the selected stack/namespace. Missing values use a consistent neutral marker; unknown/stale must never appear as healthy or successful. Preserve the exact old detailed textual output via an explicitly documented compatibility mode where necessary; retain existing JSON contract and consider `-o wide` as an optional extension, not a new requirement. Audit plain-text consumers, quickstarts and scripts before changing defaults.
- Provide `describe NAME -n NAMESPACE` as a vertical, grouped view (identity, execution, workflow, approval/review binding, retry, drift, dependency/output provenance where currently available). Retain all existing detailed status information and distinguish active from past attempts. No speculative fields.
- Present a closed review as Closed only when its internal reason proves closure; distinguish current, expired, identity changed, unknown/incomplete and invalid. Keep internal state, reason, identity, security decisions and JSON unchanged. Closure is not equivalent to a valid approval.
- For interactive `plan NAME -n NAMESPACE`, preserve the verified Terraform/OpenTofu plan contents and append the exact Plan ID, approval state and complete, copyable approve/reject suggestions only after the displayed artifact and review identity are validated and currently actionable. Include required contract fields when applicable (show clearly marked placeholders for operator-provided fields rather than inventing values). Never select a newer plan, auto-approve, substitute an old attempt or suggest approval for expired, invalid, closed or unverified plans. Retain identity binding to the actual plan, attempt, execution, workflow and target; do not reimplement or bypass existing authorization. Distinguish historical readable plans from currently approvable plans. Retain byte-for-byte raw plan output for scripts through a documented mode and preserve the original stdout behavior for non-interactive consumers as appropriate; route auxiliary information separately when needed.
- Audit `steps`, `logs`, `approve`, `reject`, `version`, `fleet`, `history`, `retry`, `impact`, `check`, run requests, workflow/contract/generator commands and help. Use simple tables for steps (NAME, PHASE, DURATION) and preserve raw external content, exit codes and error streams. Reuse existing presentation components and standard library; avoid unrelated CLI abstractions, dependency growth and feature expansion.
- Test golden snapshots and machine-readable compatibility for pending, running, manual approval, success, rejection, failure, drift, expired/closed/identity-changed reviews, unknown/incomplete observations, missing optional fields, wide identifiers, and terminal/non-interactive streams. Include negative tests for stale plan/revision/attempt or changed identity; no action suggestion or implicit decision. Test raw output byte equality and existing structured JSON consumers. Keep any YAML/output format not already supported as optional separately justified design.
- Update CLI help, README, bilingual CLI reference/Quickstarts, examples and v0.8.7 changelog. Coordinate documentation with the active documentation work rather than overwriting its branch. Qualification must demonstrate the interactive end-to-end status → plan → explicit approve/reject using the actual displayed Plan ID → status → describe flow (no JSONPath or jq), as well as continued legacy automation and the actual packaged binary. Report before/after examples and verified test results. No automatic publication or modification of the paused 0.8.6 candidate.

### H. Native Argo workflows by default in Helm

**Target for fresh v0.8.7 installations.** Install the controller without `-f`. Let operators publish compatible Argo WorkflowTemplates separately with `kubectl apply`. Stack authors choose a template by its Kubernetes name in `spec.workflowRef.name`. Adding another compatible template requires no Helm upgrade.

#### Chart defaults

The [v0.8.5 values](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/charts/iacstack-controller/values.yaml) and [main at 58a538c](https://github.com/iacstack/iac-stack-controller/blob/58a538c6bae1f5841fdc5d273c712a3741d73e4f/charts/iacstack-controller/values.yaml) are identical, although main identifies the chart as 0.8.6. Keep the deployment, image, controller identity, watch scope, concurrency, election, logging and resource defaults. Replace the bundled static alias with native discovery for new installs. Use the following public Helm values for new installations.

```yaml
replicaCount: 2
image:
  repository: ghcr.io/iacstack/iacstack-controller
  tag: ""
  digest: ""
  pullPolicy: IfNotPresent
imagePullSecrets: []

serviceAccount:
  create: true
  name: ""

controller:
  watchAllNamespaces: true
  stackNamespace: ""
  workers: 4
  leaderElection: true

argo:
  namespace: argo
  serviceAccountName: iacstack-runner

defaultWorkflow: ""
workflows: []
nativeWorkflows: []

logLevel: info
resources:
  requests:
    cpu: 50m
    memory: 64Mi
  limits:
    cpu: 500m
    memory: 256Mi
```

#### Installation and placement

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.7 -n iacstack-system --create-namespace --wait
```

- Helm `-n` chooses the controller release namespace. An empty `controller.stackNamespace` resolves to that namespace for the leader election lease and, when cluster-wide watch is disabled, the single watched namespace. With the default watch, a stack author can choose any existing namespace using `kubectl apply -n dev -f stack.yaml` when the manifest omits `metadata.namespace`.
- `argo.namespace` selects the WorkflowTemplate and Workflow namespace. Default to `argo`. For an existing installation in `argo-workflows`, append `--set argo.namespace=argo-workflows`. Allow `--set argo.serviceAccountName=terraform-runner` independently. Render the controller's Argo RBAC in the effective workflow namespace. These options do not install or relocate Argo.
- `serviceAccount` configures the controller identity. `argo.serviceAccountName` identifies the externally managed runner account in the Argo namespace. Keep WorkflowTemplates, runner RBAC, state storage and infrastructure credentials outside the chart. The infrastructure module determines its deployment targets.

#### Effective controller configuration

On fresh installs with no explicit integrations, the chart must generate the following profile from the two `argo` values. The empty lists above represent user overrides. Users should never have to supply both this profile and the shorthand.

```yaml
nativeWorkflows:
  - engine: argo
    stackNamespace: "*"
    namespace: argo
    serviceAccountName: iacstack-runner
```

- The wildcard is a proposed v0.8.7 feature. v0.8.5 requires an exact stack namespace. Match only namespaces inside the controller's watch scope. A wildcard never expands the workflow namespace, runner identity or watch scope.
- Explicit `workflows` or `nativeWorkflows` lists take precedence over shorthand generation. Do not inject an additional global profile into restricted, legacy or Tekton configurations. Allow operators to declare a global profile alongside exact overrides explicitly. Reject duplicate scopes. Keep explicit static aliases first, then exact native profiles, then a global fallback. A failed lookup or validation within an exact profile must stop there.
- In native-only mode require `spec.workflowRef.name` and resolve it against the selected profile. No template named `iacstack` is required. Document who can publish templates and which stacks may use the shared runner.

#### Preserve the execution contract

The v0.8.5 chart ships one implicit default alias, `iacstack`, with `namespaceMode: stack`, template `iacstack`, account `iacstack-executor` and `contract.authorization: true`. Its input and output keys already use the current contract. The values map those roles to Argo parameter names. Preserve the following mappings for existing integrations and use the [native defaults](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/internal/controller/native.go) for new native templates.

| Contract role | v0.8.5 bundled alias | Native Argo default |
| --- | --- | --- |
| `input.intent` | `intent` | `intent` |
| `output.executionProgress` | `execution-state` | `execution-progress` |
| `output.authorizationRequest` | `authorization-request` | `authorization-request` |
| `output.executionResult` | `execution-result` | `execution-result` |
| `output.executionBinding` | `resolved-source` | `execution-binding` |
| `output.approvalRequest` | Unmapped | `approval-request` |

Keep technical authorization enabled, preserve controller claims and review digest verification, and retain explicit human decisions for templates that request approval. Technical authorization alone does not request manual approval. Native users should not need to repeat these mappings in Helm.

#### Acceptance and migration

- Verify rendered values, controller RBAC and execution on Kind with the packaged chart and Argo in `argo` without `-f`. Repeat with a different release namespace, Argo namespace and runner account using the flags above. Check that no controller binding remains in the wrong namespace.
- Apply runner resources and a Git-backed Terraform template separately. Run NGINX from one stack namespace, approve the plan through the CLI and verify drift repair from five replicas to two. Add a second template and run a different stack from another namespace without changing the Helm release.
- Test exact overrides, missing templates, duplicate profiles, restricted watches, explicit static aliases and Tekton. Preserve default alias selection, active attempts, state isolation and namespace profiles during upgrades and rollback. Include installations relying on implicit v0.8.5 defaults. Require an explicit migration before changing an existing execution target or identity. This feature leaves cross-namespace resource binding out of scope.
- Update the chart reference and both Quickstart languages. Align the Argo install, runner resources, bindings, PVCs and templates with `argo` before removing the temporary `-f` line. Keep a documented override for labs using `argo-workflows`. Leave the published v0.8.5 procedure usable until the new chart is available.

### I. Runner-provided execution context for Argo and Tekton

**v0.8.7 goal.** A pipeline author can run a script that reads the stack name, source and operation directly from its environment. The runner prepares that environment for each step that receives the [execution intent](iacstack-execution-contract.md). No user-maintained `context.sh`, JSON parsing or shell exports from a previous container are required.

#### Proposed environment

| Variable | Value from the validated request |
| --- | --- |
| `IACSTACK_STACK` | `intent.stack` |
| `IACSTACK_NAMESPACE` | `intent.namespace`, the namespace of the stack |
| `IACSTACK_OPERATION` | `intent.operation` |
| `IACSTACK_REPOSITORY` | `intent.sourceRef.repository` |
| `IACSTACK_MODULE_PATH` | `intent.sourceRef.path` using the root convention in section A |
| `IACSTACK_VERSION` | Requested `intent.sourceRef.version`, empty when omitted |
| `IACSTACK_INTENT_HASH` | Validated request field `intentHash` |

The requested version and the resolved Git revision are distinct. Honor `pinnedReference` on retries, drift checks and destroy. Keep typed inputs in the existing JSON contract. Expose only the documented fields, pass values as data without shell evaluation, and keep credentials and arbitrary inputs out of the automatic exports.

#### Responsibilities

| Owner | Responsibility |
| --- | --- |
| Controller | Deliver the intent, coordinate lifecycle and enforce the existing approval and claim contract. |
| Runner and execution CLI | Decode and validate the intent and execution identity, populate the step environment, and provide shared operations to compute and verify the plan ID against the saved plan, revision, target binding and intent hash. Revalidate before claiming authorization. Environment variables alone cannot authorize apply. |
| Backend scripts | Configure PVC or S3, isolate state and verify the effective target binding. |
| Tool scripts | Run validation, plan, apply or destroy, and verify the result with Terraform or OpenTofu. |
| Workflow | Order the steps, mount the shared workspace, select the backend and route policy, review and authorization decisions. |

#### Acceptance and follow-up

- Exercise separate plan and apply containers on Argo and Tekton, including workflows that override the image entrypoint. Verify identical context for one execution without sourcing a helper. Cover explicit and omitted versions, root and subdirectory paths, and pinned retries. Preserve `INTENT`, `iacstack intent read`, `iacstack intent get` and existing workflow identities.
- Reject invalid identities and changes to the plan, revision or binding before mutation. Verify that approval, review digest, claim and rejection behavior remain compatible with v0.8.5.
- **After v0.8.7 ships**, migrate the Kind and EKS Quickstarts on both engines to the qualified runner. Remove `context.sh` only after verifying equivalent checks, update both documentation languages and retain the working v0.8.5 examples for older runners.

### J. Execution CLI and plan review on Argo and Tekton

**v0.8.7 decision.** Keep the existing storage model. Move engine-specific review publication and result formatting into the `iacstack` execution CLI shipped in the runner. Extend the existing `iacstack approval request` and execution result paths compatibly. Keep `kubectl iacstack plan` as the operator's verified reader. The controller coordinates decisions without reading the private review payload.

#### File sharing and review storage

The [Kind and EKS Quickstart manifests](https://github.com/iacstack/iac-stack-controller/tree/ebf5c8f6cc2ea77e103e9c6ed98c99cc676c5b9a/website/static/examples) already share files between plan and apply on both engines. Preserve a dedicated working volume per execution for the pinned scripts, module checkout, working files and saved binary plan (`change.plan`). Apply must reuse the exact reviewed plan. Keep durable Terraform state separate, on the Kind state PVC or in the EKS S3 backend.

| Engine | Internal files | Text shown to the reviewer | Workflow responsibilities |
| --- | --- | --- | --- |
| Argo Workflows | Workflow PVC mounted at `/workspace` | Workflow artifact `plan-review-text` | Declare mounts, output parameters, artifact and suspend step. |
| Tekton Pipelines | PVC-backed `work` Workspace mounted at `/workspace/work` | Immutable Kubernetes Secret per run, limited to 512 KiB of review text | Bind the Workspace, declare Task Results for metadata and use the approval gate. |

The immutable Secret is an IaC Stack integration choice. The execution CLI should prepare the Argo outputs or publish the Tekton Secret and return its UID, review digest and plan identity through the existing signal. Keep state, credentials and binary plans out of review artifacts and Task Results. Preserve the [review verification rules](managed-approval.md), scoped access and explicit approval before apply. Defer optional external review stores such as S3 or MinIO beyond v0.8.7.

#### Acceptance and migration

- Run the same tool scripts with both engines. Verify that separate plan and apply pods reuse the checkout and saved plan within a run and that retries have isolated workspaces. Verify `NoChanges` without a pending review, rejection without apply and approval followed by the existing authorization claim.
- Confirm the operator can read and approve only the matching review. Test missing artifacts, a replaced Secret with the same name but a different UID, digest mismatches and a denied read. Stop before approval if verification fails.
- After v0.8.7 ships, migrate both Quickstarts alongside section I. Retire redundant engine-specific plan, review, publish and signal scripts only after verifying equivalent behavior on Argo and Tekton.

### K. Configurable reference-runner tool versions (maintainer priority, 2026-12-28)

**Goal:** decouple updates to the main automation tools from the IaC Stack runner image release cycle, with a tested, pinned default version installed at execution time. This is an optional capability of the reference workflows and runners, not a Controller feature or new mandatory CRD field.

| Reference runner | Workflow configuration | Default |
| --- | --- | --- |
| Terraform | `TERRAFORM_VERSION` | Exact, qualified Terraform CLI version selected by runtime preparation |
| OpenTofu | `OPENTOFU_VERSION` | Exact, qualified OpenTofu CLI version selected by runtime preparation |
| Ansible | `ANSIBLE_CORE_VERSION`, `ANSIBLE_RUNNER_VERSION` | Exact, mutually compatible qualified Core and Runner versions selected by runtime preparation |

- Keep version selection in the engineer-owned, versioned workflow or runner configuration, not among Terraform module inputs or arbitrary new intent fields. An omitted variable selects the documented, pinned default in the reference workflow/runner configuration. Whether default or explicitly selected, install the requested tool at runtime without building or releasing a new image. The reference runner images do **not** embed Terraform CLI, OpenTofu CLI, Ansible Core or Ansible Runner. They contain only the IaC Stack execution CLI and the generic prerequisites required to fetch, verify, install and run the tools. For example, `TERRAFORM_VERSION=1.17.2` is an illustrative workflow setting, not a required version for all consumers. Do not implicitly resolve `latest`, auto-upgrade or fall back to some other version on errors.
- Maintain separate Terraform, OpenTofu and Ansible reference runner profiles and their default non-root behavior; share the minimal base where suitable. Keep previously released image tags intact and support existing custom/preinstalled tool images as an explicit alternative, not the new reference default. The IaC Stack execution CLI stays pinned to the compatible runner image and contract. Git, Bash, jq, Python and OS dependencies remain normal image dependencies; provider plugins, playbook roles, collections and cloud-specific Python packages are still declared by the existing automation. Defer optional AWS CLI/Azure CLI dynamic versions to a later use case.
- Prefer a small shared preparation mechanism, with official Terraform and OpenTofu distributions and pinned Python packages for Ansible Core and Runner in an isolated writable virtual environment. There is no requirement to depend on tfenv or tofuenv. Validate exact version/architecture, official artifact integrity, package provenance and compatible Python/Ansible dependency resolution. Install without root or changing the immutable image or global system environment; fail clearly when the chosen version is unavailable, untrusted or incompatible. The default path requires access to the official distribution sources or an approved mirror. Optional verified caches or an approved offline mirror may avoid repeated network downloads, but preparation and selection still occur at runtime. No mandatory paid service, arbitrary download source, implicit latest, unverified payload or fallback to a preinstalled version.
- Resolve and verify the effective tool version and binary/package identities before planning or checking. Record them with the actual execution metadata and retain them through separate plan/apply containers, review, approval, authorization, retries and governed cleanup/destroy, as applicable to the existing contract. Use the same verified toolchain and saved binary plan across plan/apply; do not allow a change of environment, tool version, binary digest or dependency lock to silently reuse earlier authorization. Ansible check/apply similarly use the same qualified versions and dependency set. Preserve requested source version versus tool version as separate concepts. No new cross-step mutable global cache; if caching, key by tool, exact version, architecture and verified digest and check integrity on reuse.
- Integrate preparation with the explicit step-launcher contract in section I; all participating Argo/Tekton containers must see the effective immutable execution toolchain, including when a workflow overrides the image entrypoint. Enforce exact, validated versions through the existing workflow/configuration and current authorization boundary; environment variables alone are not authorization or a mechanism to bypass it. Support AMD64/ARM64 where artifacts exist; keep custom images and direct legacy execution paths usable. Do not introduce cloud storage/cost or new Controller configuration for this reference feature.
- Keep image scanning, applicable licenses/notices, SBOM/provenance and release qualification. Removing the four tool payloads from the reference image removes that embedded software from its image inventory, reducing the need for image rebuilds when a tool version changes. It does not guarantee zero vulnerabilities: the runtime-selected tools and dependencies must also be assessed, and the base image still needs security updates. Inventory and preserve applicable notices for downloaded components as part of the effective runtime payload. Do not claim an execution is safe solely from the base image scan.

**Reference versus production runner:** runtime download and installation are intentional adoption conveniences. Document clearly that they can increase workflow startup/execution time and depend on the availability of approved artifact sources. For production workloads, recommend an organization-owned runner image with explicitly selected, preinstalled, tested dependencies and tool versions, pinned image digest, routine security maintenance, and the same IaC Stack execution contract; this is guidance, not a mandatory architecture. The reference runner remains available for flexible evaluations and other appropriate use cases.

#### Documentation disclaimer (EN/PT-BR)

Use the following visible notice in the relevant reference-runner and Quickstart documentation after v0.8.7 qualification; do not imply that this behavior is already available in v0.8.5.

**EN**

> **Reference runners:** These images are designed to simplify adoption and experimentation. Terraform, OpenTofu, Ansible Core and Ansible Runner are downloaded and installed at execution time, using the configured versions. This can increase workflow execution time and requires access to an approved distribution source or verified cache. For production environments, we recommend using a dedicated, versioned runner image with the required tools and dependencies already installed, tested and maintained by your platform team. IaC Stack supports both approaches through the same execution contract.

**PT-BR**

> **Runners de referência:** Estas imagens foram criadas para simplificar a adoção e a experimentação. Terraform, OpenTofu, Ansible Core e Ansible Runner são baixados e instalados em tempo de execução, conforme as versões configuradas. Isso pode aumentar o tempo de execução do workflow e exige acesso a uma fonte de distribuição aprovada ou cache verificado. Para ambientes produtivos, recomendamos utilizar uma imagem de runner dedicada e versionada, com as ferramentas e dependências necessárias já instaladas, testadas e mantidas pelo time de plataforma. O IaC Stack suporta as duas abordagens por meio do mesmo contrato de execução.

**Acceptance:** demonstrate (a) inspect each new image to prove all four tool payloads are absent before runtime and execute with its pinned default installed by Prepare, (b) run two distinct verified tool versions using the same immutable reference image digest, (c) separate plan/apply (or Ansible check/apply) steps reusing the selected exact toolchain, (d) safe failure for unsupported/invalid versions and integrity mismatch, (e) no reuse of approval when the plan/toolchain identity changes, (f) isolated retries and compatibility with already-managed state/credentials, (g) exact version reporting and ARM64/AMD64 as supported, and (h) no regression of the legacy workflow or the default path. Cover Terraform, OpenTofu, Ansible Core and Ansible Runner with unit/fixture and applicable Kind tests. Update both reference guides and runner documentation with a one-variable example, runtime network prerequisites, safe pinned runtime defaults, optional verified cache/offline mirror and the existing custom image alternative. Keep the existing official delivery flow; no independent publication or automatic release.

### L. Integration and operational diagnostics (maintainer priority, 2026-12-28)

**Goal:** help a new operator identify configuration problems before the first real execution, and help an existing operator understand what happened and what to do safely. Both experiences belong primarily to the `kubectl iacstack` operator CLI. Reuse deterministic observations and current contract validation, not an AI service or new infrastructure executor. The Controller or runner should change only if necessary to expose accurate, bounded diagnostics; do not change execution or authorization semantics.

#### First-execution integration diagnosis

- Evaluate a small read-only `kubectl iacstack doctor` command or extension of existing contract validation; select the simpler compatible interface during design. Accept the operator's explicit namespace and target workflow/profile. Display actionable pass/warn/fail/unknown observations of installed CRDs and served API compatibility, controller availability, engine and workflow/template registration, expected namespaces, runtime ServiceAccount, workflow contract, relevant roles/permissions and workspace/storage prerequisites. Reuse existing `workflows`, `contract validate/test` and Kubernetes discovery; do not claim an actual cloud permission, runtime connection, workload identity or network path was verified from manifests alone.
- Explain what was checked, the observed failure and how to correct it. Distinguish NotFound, Forbidden, incompatible, not configured and unavailable/unverified. Avoid duplicative command output. Respect the caller's Kubernetes RBAC and namespace scope, no escalation, no resource creation, no apply, no secrets/token contents, no disabling auth, no paid infrastructure. For environment checks that cannot be read or established, say Unknown and suggest the relevant authorized verification.
- Cover a clean Kind install, missing engine/controller/CRDs, wrong namespace, missing workflow, malformed/incompatible contract, missing runner account, forbidden reads and unavailable dependencies. Include both engines and explicit fixture-based negative cases; verify that the diagnostic itself never mutates resources.

#### Operational diagnosis

- Extend section G's compact `status` and detailed `describe` using real, sanitized recorded evidence; identify the current attempt, failing stage/step and category, cause when actually known, and the next safe read-only or explicitly authorized action. Distinguish a missing/forbidden or failed parameter read from an invalid contract; distinguish preparation/validation, dependency blocked, policy denied, review expired, authorization blocked, actual tool failure, confirmed terminal result, and uncertain external outcome after a claim. Preserve status values, exact reason/evidence and JSON compatibility; don't invent causes or interpret an absent signal as failure or success.
- Show effective tool version, resolved source/module revision and applicable provenance when actually observed (sections I–K), not merely the requested values. Preserve privacy, bounded diagnostics, RBAC and no raw credentials, state or sensitive plan output. No new result schema unless needed for a demonstrated gap; any additional evidence is optional, bounded and backward compatible.
- On uncertain outcome, recommend observing the intended target and existing execution evidence before any retry; only suggest existing RetryRequest/ReconcileRequest or explicit approved actions when permitted by the actual state and contract. Never auto-retry a potentially mutating operation, grant approval, force-unlock state or claim remote resource truth without a verified result. Do not broaden the CLI authority.
- Ground fixtures in actual [LAB-005 adoption results](https://github.com/iacstack/iacstack-labs/blob/1fca10b26b7522455c488652180f2f314f322938/reports/LAB-005/web085-281509.md): a parameter-reading error surfaced as contract invalid; an Ansible runner failure after claim was recorded as OutcomeUncertain and required operator verification before a new reviewed attempt. Include successful, rejected, technical error, uncertain result, missing/stale evidence and insufficient-RBAC cases. Keep CLI output actionable and deterministic; use golden tests and compatibility tests, plus real local Kind evidence for the supported workflows. Update English and Portuguese CLI/adoption guides after qualification. Backstage/MCP may later consume compatible diagnostic evidence independently, without expanding this release's acceptance into client reimplementation.

**Out of scope:** novel automation engines, new operations/CRDs, new policy packs, new commercial features, cross-namespace binding, implicit cascading Apply and unrelated refactors. Do not make all future 1.0 opportunities prerequisites for 0.8.7. Success is an understandable beta API with verified backward compatibility and no unintended change in infrastructure or governance.

See the pinned [0.8.5 CRD](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/config/crd/iacstack.yaml), [API reference](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/content/docs/reference/iacstack-api.pt-br.md), [execution contract](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/docs/iacstack-execution-contract.md), [output ADR](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/docs/adr/0029-native-public-output-composition.md) and [release process](../RELEASE_PROCESS.md). All other product opportunities below remain unscheduled.

## Track 1 — Adoption roadmap

**Goal:** help a new engineer understand, install and use the product with their existing automation, without requiring the maintainers to guide every step.

### A. Terraform and OpenTofu

- Three concise, linear Quickstarts: Kind with local PVC, an existing Kubernetes cluster with its StorageClass, and EKS with S3. Use manual approval for the initial journey. Explain all prerequisites, identity and resource changes; show the relevant intent YAML and how to clean up.
- Use the CLI's workflow generation and deterministic contract validation when qualified. Retain native, editable Argo and Tekton reference manifests and engineer-owned scripts; no mandatory abstraction or second execution engine.
- Separate guides for Direct Apply, Manual Approval and Policy Gate; demonstrate plan, review, apply, verification, drift, no-change and governed cleanup where supported.
- Explain state ownership, backend choices, workflow requirements and differences between Terraform and OpenTofu. Clearly distinguish local examples, AWS sandbox evidence and release qualification.

### B. Ansible reference workflows

Develop two optional, generic recipes through Ansible Runner:

1. **Direct Execution:** run an engineer-defined playbook and verify its intended result.
2. **Check & Approval:** check/diff where supported, present bounded evidence for review, execute after the required approval, and verify the result.

The reference runner accepts the playbook reference, inventory and native JSON extra variables, with optional tags or host limits as appropriate to the recipe. Use documented directory conventions and explicit, versioned dependencies; support operator-selected execution environments. The engineer owns playbooks, roles, collections, inventory, identity and runtime configuration. The controller does not infer or install Ansible dependencies or interpret the playbook.

Normalize available execution events and statistics into sanitized evidence of tasks, changed/unchanged results, failed and unreachable hosts. Check Mode is a partial prediction, not a Terraform saved plan and not a guarantee of no external effects for arbitrary playbooks. Expose incomplete observations and unsupported capabilities honestly.

Start with a disposable Nginx configuration example, demonstrate observed configuration drift and verification, and then validate additional Day-2 recipes as justified.

### C. Shell integration and SDK

Develop a small, optional Shell integration library around the supported CLI and execution contract. Make it easier for engineers to retain existing scripts and emit progress, outcomes, observed changes, authorized output references and verification evidence.

Provide a simple example and, when appropriate, distinct inspection, review, execution and verification phases. Script behavior, error handling, idempotence and postconditions remain implementation-owned. A successful process exit alone is not proof that the desired condition was reached. The library is neither an executor nor a new permission surface. Do not impose one script layout or require a separate controller.

### D. Day-2, events and operational adoption

- Demonstrate approved operations on disposable lab resources, such as power-state management and configuration verification. Model no-change, failure, incomplete evidence and confirmed results accurately.
- Show optional external event integrations as requests to the existing orchestration model. Start with observation and human-reviewed actions; any operational automation remains operator-owned, scoped, explicitly authorized and subject to the existing governance. Do not promise remediation for arbitrary events or targets.
- Use supported schedules, on-demand requests, drift detection, suspension and observed outcomes in coherent problem-oriented examples.
- Prefer one reusable recipe to many nearly identical variants. Test the intended workflow on its actual supported engine and environment; capture evidence for the specific version.

### E. Experience, knowledge and community

- Organize the learning path by problems engineers recognize: provision existing modules, govern a change, configure a server, operate a resource, investigate a failed or drifting stack, consume a Golden Path.
- Maintain concise English and Portuguese documentation with visible manifests and clear commands. Offer deeper guides separately.
- Backstage: demonstrate platform authors publishing reusable, versioned offerings and squads consuming them through reviewed GitOps. Keep organization-specific rules and permissions with the host platform, not an imposed plugin data model.
- MCP: guided, version-aware product knowledge, workflow drafts, deterministic validation guidance and sanitized, user-reviewed product feedback. Retain independent non-AI CLI/documentation paths. See the [MCP roadmap](https://github.com/iacstack/iacstack-mcp/blob/main/ROADMAP.md).
- Use short problem-led demonstrations and longer walkthroughs where additional explanation helps, with English narration and Portuguese subtitles; link each demonstrated recipe to the corresponding guide. Recruit external lab testers and ask them to complete at least one unassisted journey.
- Measure installation success, time to first valid workflow, manual changes, diagnostic clarity, successful completion and independent feedback. Record the first blocker and distinguish documentation, integration, environment and product defects.

## Track 2 — Product roadmap (unscheduled)

These initiatives consolidate future research and existing candidates. They are optional capabilities, not promises for a particular version. Evaluate what already exists on the qualified baseline before proposing any new contract.

### 1. Intelligent Planning & Drift

The existing [roadmap initiative](https://github.com/iacstack/iac-stack-controller/issues/1#issuecomment-8090761410) remains the most promising strategic opportunity to evaluate if adoption establishes a need.

- **Structured Change Summary:** bounded, sanitized change summaries for Terraform/OpenTofu and comparable evidence for other tools when supported. Distinguish create, update, delete, replacement, changed outputs, destructive operations and unknown values. Do not treat different preview mechanisms as equivalent.
- **Drift Evidence & Classification:** distinguish previous observations, observed infrastructure and desired configuration; differentiate external changes, intent changes, mixed changes, convergence and incomplete observation. Correlate evidence with the actual revision, attempt and policy decision. Attribute cause only when supported by evidence. Consider bounded observation history and retention.
- **Output Contracts V2:** build on existing dependency and output evidence, evaluate granular fingerprints and declared consumer dependencies, and selective checks for genuinely affected consumers. Coordinate with the [Backstage roadmap](https://github.com/iacstack/backstage-plugin-iacstack/blob/main/ROADMAP.md) on dynamic cross-stack output bindings. Values stay in authorized execution flows or approved external stores; no raw state exposure or implicit apply authorization.

The workflow and runner extract evidence. The controller can use appropriate bounded contract data for lifecycle and impact; CLI, Backstage, MCP and observability clients present it within their existing boundaries.

### 2. Intelligent Automation & Verification

A separate opportunity, applicable to Ansible, Shell, Terraform/OpenTofu and other tools:

| Pillar | Intent |
| --- | --- |
| Structured Execution Evidence | Explain what actually happened during a workflow using bounded, sanitized results rather than only logs. |
| Target Coverage | Distinguish expected, observed, completed, missing and inconclusive targets when the workflow can establish those facts. |
| Postcondition Verification | Verify the intended outcome instead of relying solely on process exit or an accepted asynchronous request. |
| Idempotency & Convergence | Assess whether the automation reaches and maintains the desired condition, where its semantics support an appropriate check. |
| Automation Capabilities | Evaluate explicit, optional and verifiable declarations of preview, drift, evidence, verification, coverage and output capabilities, including unsupported and partial states. |

Begin with reference implementations and clients; do not assume a new controller schema is required. A capability declaration cannot grant authorization. Any future recovery/checkpoint model must distinguish confirmed results from unknown ones and preserve existing governance; it cannot authorize skipping steps or repeating uncertain changes.

### 3. Operations, governance and observability

Preserve the [feature candidates backlog](feature-candidates.md), with no duplication of delivered behavior:

- Operational status, actionable diagnostics, bounded history and immutable evidence references.
- Fleet observability, trustworthy metrics and optional dashboards, without high-cardinality or sensitive data in controller status or metrics.
- Resolved module/provider version inventory, shared-module impact and progressive rollout patterns.
- Drift-remediation quarantine, lifecycle expiry and inter-stack exclusion only where a demonstrated gap remains after existing capabilities are evaluated.
- State-lock and interrupted-execution diagnosis, preserving backend ownership and existing recovery rules.
- Independent Policy Gate and MCP improvements, with their own compatibility, review and qualification.

### 4. Further opportunities

Consider planning/observation performance and freshness, reference patterns for protecting state and plan artifacts, brownfield discovery and governed adoption, and other integrations only where adopter needs justify investment. Keep them in the unscheduled backlog; favor tool-native features and reference recipes before adding product contracts.

## Decision and qualification criteria

A future core change must solve a reproducible adopter problem, provide meaningful value across supported workflows, and not be adequately solved in documentation, a reference runner, CLI or client. Define acceptance evidence, compatibility, responsibilities and lifecycle implications during maintained issue/design review. Use the existing process and human approvals; preserve ADRs, evidence and previous behavior. No future capability is an automatic prerequisite for 1.0.

The stable release must be understandable and usable by new adopters, with independently qualified artifacts, supported installation and migration, reliable lifecycle and documented contracts, proportionate functional coverage, diagnostics, and real user feedback. Preserve version-specific and environment-specific evidence. Do not move qualification gates or reinterpret incomplete results to achieve a release.

## Related records and historical planning

The [feature candidates](feature-candidates.md), [execution contract](iacstack-execution-contract.md), [release process](../RELEASE_PROCESS.md), [Backstage roadmap](https://github.com/iacstack/backstage-plugin-iacstack/blob/main/ROADMAP.md) and [MCP roadmap](https://github.com/iacstack/iacstack-mcp/blob/main/ROADMAP.md) retain component details and design history. This document is the ecosystem-level prioritization; component status must be verified against actual released versions and evidence.

---

# Historical roadmap archive

> The material below preserves original milestones, dates, links, acceptance details and historical decisions for traceability. Its release dates, phase ordering, version assignments and statements of then-current support are **historical rather than current commitments**. The adoption-first strategy and unscheduled product opportunities above take precedence. Do not infer current capabilities from this archive.

## Original product roadmap
IaC Stack is a Kubernetes controller for orchestrating provisioning and Day-2 operations. It reconciles the declared intent, coordinates executions and records outcomes. The registered workflow owns the tool-specific steps, policy evaluation and infrastructure changes. Argo Workflows is the supported execution engine today.

> Potential improvements without dates or delivery commitments are tracked separately in the [feature candidates backlog](feature-candidates.md). They are not release gates or committed roadmap items.

## Released and validated baseline

- **[v0.2.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.2.0):** on-demand and calendar-based reconciliation with IANA time zones, fleet discovery by namespace, label and state, and operational metrics. Cron and API requests trigger reconciliation; neither authorizes an infrastructure change.
- **[v0.3.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.3.0):** a cluster-wide watch by default with a restricted option, stack-local execution and ServiceAccounts, and additive execution-output aliases that preserve earlier mappings.
- **[v0.4.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.4.0):** read-only `kubectl iacstack status` connects the stack, the reconciliation request and the recorded attempt without requiring read access to Argo Workflows. The [JSON contract](reconciliation-triggers.md#public-status-contract) distinguishes a missing request from a forbidden read and links policy decisions only to the displayed execution. Release evidence includes focused Terraform scenarios, packaged install and upgrade, and public quickstart acceptance in Kind; it does not imply fresh EKS acceptance.
- **Independent Ansible preview:** the [Nginx lab](https://github.com/iacstack/iac-stack-controller/actions/runs/50675411203) on v0.3.0 exercised creation, observed drift, repair and a no-op repeat in Kind. This is not v0.4.0 or EC2/SSM qualification.

The current resource is `IaCStack` in `iacstack.io/v1alpha1`. Read the [contract compatibility policy](../RELEASE_PROCESS.md#contract-compatibility-policy) for patch and minor releases and the packaged upgrade gate. The API and product version are separate; this policy does not declare a stable v1 API. The [EVO identifiers and original proposals](planned-evolutions.md) remain available as design history.

**Published v0.5.0 — December 23, 2026:** optional fleet observability/Grafana and individual OnDemand requests are released. Qualification covers Terraform and OpenTofu in Kind, including exact-package installation, v0.4.0 upgrade/rollback and public consumption; the [release notes and acceptance links](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.5.0) identify the immutable artifacts and distribution review. The separate pre-release 40-case and 42-case snapshots, 14 embedded governance checkpoints and fleet checks remain in the [bounded engineering evidence](design/evidence/rfc-002-003-kind-20261223.md). EKS qualification and demos are deferred to a future Labs session; these Kind results do not establish AWS or production qualification.

## Q1 2027 — Road to v1.0: IaC Stack and IaC Policy Gate

**Status:** planned roadmap, not a statement of shipped support. The releases above establish the Controller baseline; the independent [IaC Policy Gate v1.1.0](https://github.com/iacstack/iac-policy-gate/releases/tag/v1.1.0) is the Gate baseline. The target is to complete as much as possible by **March 10, 2027**, with March 10 as the release go/no-go. March 11–31 is a maintenance and feedback window, not a dependency for the release. IaC Stack v1.0 is quality-gated; Policy Gate keeps its own versioning.

> Execution, governance and continuous infrastructure operations with predictable contracts, regardless of whether humans or AI agents authored the code.

- **IaC Stack Controller:** coordinate provisioning and Day-2 operations with Kubernetes intent, reconciliation and governed workflows.
- **IaC Policy Gate:** evaluate Terraform/OpenTofu changes before apply using versioned policies, structured findings, decisions and evidence.
- **MCP:** give development agents access to structured evaluation and read-only operational diagnostics.
- **Backstage:** provide a platform experience for discovery and visibility across domains.

The products stay independent. The official integration is optional, workflow-first and does not put a policy engine into the controller or require a new HTTP API on the Gate.

### Sprint 1 — January 4–15: contracts, architecture and initial integration

- [x] Record the [RFC-001 integration proposal](design/rfc-001-iac-policy-gate-integration.md) in the repository.
- [x] Finalize the RFC's evidence and acceptance contract: stack UID, attempt, immutable revision, Workflow UID, intent/plan digests, pinned policy-pack revision and content digest, deployment policy/context digests, profile, decision, reason, trigger and any available approval evidence. Publish a sanitized review snapshot before approval and link terminal evidence to the same plan and attempt.
- [x] Design the summary in existing status and JSON CLI output, preserving the current attempt/Workflow UID binding, reason, artifact reference and compatibility guarantees. Do not expand the CRD or Go binaries unless a proven limitation requires it.
- [x] Publish optional official learning WorkflowTemplates for Terraform and OpenTofu. Evaluate the full JSON plan with a pinned Gate, preserve `Allow` → `AutoApply`, `RequireApproval`, and `Deny` routing, fail closed on technical failures, and retain mandatory authorization and saved-plan integrity checks.
- [ ] Consolidate public messaging for both products without losing the provisioning and Day-2 positioning. Fix the Quickstart wording in the Portuguese Policy Gate Labs page and add clear cross-product integration calls to action on both home pages.
- [x] Run the first integrated local Kind scenario; keep claims about released capabilities and planned work distinct. [RFC-001 technical record](design/rfc-001-iac-policy-gate-integration.md#16-registro-de-qualificação--2026-12-22): independently reviewed reinforced Kind scope on both engines, 2026-12-22; RFC-001 closed on 2026-12-22 after the bilingual learning guide and cross-product links were published. The reinforced profile remains in Labs; a second public template is not required.

**Deliverable:** documented contract, working reference workflow and first integrated Kind execution.

### Sprint 2 — January 18–29: integrated governance and Day-2 evidence

- [x] Qualify Terraform and OpenTofu → Policy Gate → decision/review/apply → traceable evidence end to end in Kind (reinforced Labs profile). Cover auto-apply, approval and rejection, policy denial, errors, no-change, plan tampering, drift, retry isolation, diagnostic continuity and RBAC as specified in RFC-001.
- [ ] Repeat the Ansible/Nginx Kind lab on the current release; distinguish the older v0.3.0 independent result from new validation.
- [ ] Validate Terraform-provisioned EC2 and Ansible configuration over SSM in an AWS sandbox, including reachability, Nginx HTTP health, correction of configuration drift and idempotence.
- [ ] Demonstrate external reconciliation requests through the Kubernetes API. An EventBridge or monitoring integration can issue the request; it does not by itself grant approval or authorization.
- [ ] Validate an AWS CLI/Bash scheduled start/stop workflow against scoped lab instances, including no-op and suspension. If timing is tight, move this example to the next available slot; it must not block Sprint 3.
- [ ] Invite two or three external lab testers by January 29. Seek one or two unassisted cold installs in late January or early February with the released Kind quickstart and standalone Policy Gate fixture, capturing the first blocker and whether waiting/blocked reasons were understandable.

**Deliverable:** evidence for the principal use cases. Kind uses real local resources; AWS EC2.19 may be demonstrated separately with an offline synthetic plan, not represented as live AWS provisioning.

### Sprint 3 — February 1–12: agent-friendly Policy Gate

- [ ] Evolve the findings JSON with rule ID, severity, resource address, affected attribute, reason, remediation hint and profile where supported by actual evidence. Preserve existing names, types and semantics; new fields must be optional.
- [ ] Provide deterministic, actionable feedback for humans and agents without inventing a fix or automatically changing infrastructure.
- [ ] Implement native SARIF output. Validate its schema and verify a real displayed GitHub code-scanning alert for a finding with an evidence-backed source mapping. Never invent file paths or line numbers for a plan-derived finding; preserve unmappable findings in JSON and the CI summary rather than silently dropping them.
- [ ] Add automated contract tests for JSON, SARIF, inconclusive evidence, and mapped/unmapped findings.
- [ ] Publish the guide: code authored by a human or agent → evaluation by Gate → review → governed execution by Stack. Reuse the published, searchable 54-control [AWS FSBP catalog](https://policygate.iacstack.io/aws/#catalog) as the basis for rule and remediation documentation.
- [ ] Capture early external tester feedback and fix onboarding blockers; ask an available tester to repeat an integrated candidate before the final freeze.

**Deliverable:** Policy Gate provides structured, trustworthy, actionable feedback for engineers and agents.

### Sprint 4 — February 15–26: MCP, observability and platform experience

The [RFC-006 MCP integration proposal](design/rfc-006-mcp-integration.md) defines two optional, independently released servers (Stack diagnostics plus authorized requests, and read-only Gate evaluation), with no presumed controller changes. The initial implementation is Stack MCP only; Gate MCP is deferred to a future independent delivery. The Stack MCP read-only milestone is internal; its first public delivery includes qualified opt-in operations. RFC-005 remains a separate controller proposal for drift-remediation windows and safe manual retry.

- [ ] Policy Gate MCP (deferred, separate future delivery): local, read-only evaluation and structured feedback; no mutation of source code or infrastructure by the server.
- [ ] IaC Stack MCP (RFC-006): diagnostic reads (status, fleet, dependencies, available history, steps, logs and authorized artifact references) and qualified opt-in reconcile/OnDemand requests with explicit confirmation; retry only if supported safely. Preserve RBAC, GitOps ownership and governance; no autonomous approval, direct apply or spec edits.
- [ ] Add contract tests for the MCP surfaces and their authorization/error behavior.
- [ ] Deliver Backstage plugin under [RFC-004](design/rfc-004-backstage-integration.md): catalog/self-service, diagnostic reads, history, dependency topology and authorized operations. Read-only is an internal milestone, not the public plugin scope. Existing POC preview is not live integration evidence.
- [ ] Provide optional Prometheus/Grafana dashboards grounded in actual controller metrics; no Grafana dependency in the controller.
- [ ] Validate a mixed-state fleet of 100 stacks: queue, latency, stability, filters, namespace boundaries, restart/recovery and no duplicate applies. Increase execution concurrency gradually; 100 stacks do not imply 100 simultaneous applies.

**Deliverable:** products accessible through CLI/API, agent tools and the platform portal, with measured operational behavior.

### Sprint 5 — March 1–10: stability, adoption and release qualification

- [ ] Freeze public contracts targeted by the IaC Stack v1.0 candidate; document API version and product stability separately. Review remaining compatibility risks and migration guidance.
- [ ] Qualify the packaged clean install and Helm/CRD upgrade from the latest published release, preserving the existing stack UID, backend and state key, and successful reconciliation after upgrade. Handle CRD updates explicitly.
- [ ] Repeat critical concurrency, restart, interruption, authorization, failure, security and supported recovery scenarios. Verify no duplicate or unauthorized applies; document recovery and rollback limits rather than implying infrastructure changes can automatically be undone.
- [ ] Review vulnerabilities, namespace isolation, RBAC, credentials, operational documentation and support boundaries.
- [ ] Collect feedback from the two or three external lab pilots, including an integrated-candidate rerun where available. Record friction and resolve important issues before the freeze, rather than beginning all pilot recruitment in March.
- [ ] Record the Terraform + Policy Gate, Ansible/Day-2 and, if ready, MCP diagnostic demos; include the operator walkthroughs "What happened to my stack?" and "Which stacks need attention?".
- [ ] Prepare release notes, English/Portuguese documentation, community announcement and reproducible technical examples.
- [ ] On March 10, publish v1.0 only if the stability gate passes; otherwise publish an explicitly labeled candidate if its safety and qualification permit, and defer stable release until the remaining blockers are resolved.

**Deliverable:** qualified candidate, real demonstrations and a coordinated launch when the evidence supports it.

### March 11–31: low-touch maintenance and feedback

Monitor feedback and address necessary fixes without depending on complex new acceptance work. Schedule larger changes for the next planned release. Do not use the maintenance window to bypass the March 10 quality decision.

### v1.0 release gate

The core Controller stability gate requires evidence of:

- Documented and tested API, CLI and execution contracts, including the existing [patch/minor compatibility policy](../RELEASE_PROCESS.md#contract-compatibility-policy).
- Reproducible installation and upgrade without recreation of existing stacks or loss of state identity.
- Reliable continuous reconciliation, exclusive attempts, authorization, approval, failure handling and recovery.
- Optional official Policy Gate workflow with audit-ready evidence and independent products.
- Qualified Terraform and OpenTofu workflows and the principal announced Ansible/Day-2 scenarios. Scheduled start/stop is a valuable but independently deferrable example.
- Security, least-privilege RBAC, namespace isolation and documented operational limits.
- Recorded mixed-state scale tests and current bilingual documentation.
- Useful external lab feedback about installation, diagnosis and real adoption friction.

MCP, SARIF and Backstage remain ambitious Q1 objectives with their own maturity and testing criteria; they must not delay the Controller's stable v1.0 when the core gate is met. Do not promote an integration's maturity merely because the Controller is stable.

### Parallel or post-v1.0 opportunities

- [RFC-008 — Dependency impact](design/rfc-008-dependency-impact.md) adds a namespace-scoped impact query and immutable checks triggered explicitly or by verified public contract changes. The development branch also contains [RFC-007](design/rfc-007-tekton-engine.md) as an optional Tekton adapter. Argo remains the default. Integrated acceptance with RFC-004 and RFC-006 is pending.
- [RFC-005 — Drift remediation windows and manual retry](design/rfc-005-change-windows.md): proposed temporal authorization exclusively for periodic automatic drift remediation while continuing detection; explicit creation, updates, API requests and Day-2 operations retain existing governance. Also formalizes the existing administrative retry as a safe delegable request and official CLI command for Backstage/MCP, preserving GitOps intent and original trigger. Core release target pending refinement.

- Additional Backstage capabilities beyond the RFC-004 first public delivery.
- Brownfield adoption without resource recreation, staged agent rollout, emergency observe-only operation and additional Day-2 recipes.
- Port, Tekton and other adapters when justified by adopter feedback.
- Additional MCP operations beyond the limited RFC-006 request scope only after explicit authorization design, audit, security and contract review.

### Working agreements and public launch

- Small, independently reviewable PRs. Agree on contracts before implementing them and use automated contract tests and independent review.
- Maintain English/Portuguese documentation alongside implemented features. Qualify rigorously in Labs and publish simple, complete, human-readable workflows first. Keep technical evidence and advanced hardening in the separate qualification/security track; enrich public documentation progressively as adoption needs arise. Do not equate a learning example with the reinforced qualification profile. Keep reference patterns distinct from executable, qualified labs. Preserve the existing docs-only CI scope.
- Keep Kind, AWS sandbox, release upgrade, scale and community feedback evidence separate. Reuse validations where appropriate rather than repeating expensive batteries for documentation-only changes.
- Review the roadmap weekly and adjust priorities against evidence; concentrate maintainer effort on product/architecture decisions, real-world qualification and community feedback.
- Public positioning: **declare, verify, execute and track infrastructure changes**, preserving existing modules, state, tools and team-owned policies. AI-assisted development amplifies the experience; it does not replace deterministic governance, nor is AI adoption required.
- Demonstrate a governed Terraform change from intent to verified outcome, a Day-2 configuration lifecycle, and (when ready) an agent or portal explaining the result. Invite users to install, test labs and contribute.

## Detailed implementation and acceptance backlog

The following sections preserve the existing post-v0.4 product roadmap, including prior design detail and acceptance recipes. Q1 ordering and release criteria above take precedence; these details remain useful for implementation and later iterations.

## 1. Operational contract and stability

- **Diagnostics and fleet:** build on the released CLI. Make remaining block reasons actionable, correlate the trigger, attempt and exact Workflow with supported logs, plan or report, and distinguish unevaluated results from no drift. Reuse existing status where possible. Keep execution history and large or sensitive artifacts out of CR status; document retention and access. Retain the 100-stack mixed-state validation target from EVO-003, including combined filters, namespace isolation, stale or expired decisions and recovery.
- **Governance:** standardize a policy summary with a reason and report reference where needed. Keep human approval separate from technical authorization. OPA, IaC Policy Gate, Checkov/Trivy and Infracost belong in reference workflows, not in the controller. The [completed RFC-001](design/rfc-001-iac-policy-gate-integration.md) defines the optional Policy Gate reference workflow, evidence lifecycle and acceptance criteria for Q1 2027.
- **Observability:** provide optional dashboards for an existing Grafana/Prometheus installation, without adding a Grafana dependency to the controller.
- **Compatibility:** enforce the policy on CLI, Helm and API changes. Preserve legacy aliases and active attempts on upgrade. Set criteria for a v1beta1 API and a stable product release independently; evolve the schema for concrete needs.

## 2. Hands-on and acceptance roadmap

Keep one progressive, hands-on index that links to the existing guides rather than duplicating instructions. Each walkthrough states the request, how the operator follows it through the Kubernetes API or CLI, the expected decision and outcome, and the cleanup. Label recorded Kind and EKS evidence separately; planned examples are not validated support.

### Current Terraform lifecycle

Present the existing behavior in five short walkthroughs, using the [README hands-on links](../README.md#hands-on-scenarios) and the [existing E2E suite](../tests/e2e/README.md):

1. **Direct apply:** create an `IaCStack`, follow plan/apply and inspect the final status without human approval.
2. **Manual approval:** inspect the saved plan, approve one request and reject another; verify nothing applies in the rejected case.
3. **Policy governance:** evaluate the plan with OPA and show when policy allows the workflow to proceed, asks for approval or blocks it.
4. **Continuous reconciliation:** change a managed setting outside the workflow and show detection, policy-controlled correction and verification. Include a no-change run.
5. **Lifecycle and cleanup:** follow a stack update and then a governed destroy on disposable resources. Contrast it with `Retain`; make clear that deleting the declaration does not always delete the infrastructure.

**Short diagnostic beat for existing demos:** in the Terraform direct, manual and OPA walkthroughs, stop once at the IaCStack condition, show the matching Workflow step and its review artifact, then connect the decision to the final status. Reuse that beat in the planned Ansible example with its own check or report rather than calling it a Terraform plan.

### Keep validating the released reconciliation triggers

- **Cron:** use a short calendar schedule with an explicit IANA time zone. Verify exclusivity with the interval, suspension, restart and no overlapping executions.
- **On demand:** request reconciliation of the existing stack via the API without changing its spec. Verify targeting, duplicate handling and that workflow approval applies the same way as for a scheduled check.

### Next Day-2 milestone: validate the Ansible workflow

- **Local first:** repeat the published-version Kind test against the version being demonstrated. Keep the v0.3.0 result labeled separately until that run passes.
- **Day 1 in an AWS sandbox:** Terraform provisions a disposable EC2 instance; a separate Ansible stack connects via SSM, installs Nginx, waits for reachability and verifies an HTTP response. Repeat and verify no change. The EC2/SSM journey is planned until validated end to end.
- **Day 2, via cron:** the Ansible stack checks a small, reversible hardening setting daily. Induce a deviation and show detection, approval or automatic correction according to policy, and verification.
- **Day 2, on demand:** change that setting, or use the health of a lab agent as a follow-up. Send a signal through an external adapter to the reconciliation API. Verify that only the existing Ansible stack runs, no Terraform apply is needed and approval rules still apply. An unreachable host is a check failure, not evidence of drift.
- **Follow-up configuration example:** maintain a managed proxy setting on the lab VM, using the same Ansible workflow contract. Keep cloud-specific inventory, transport and credentials out of the controller.

### Planned: operations without Ansible

- **Scheduled VM power state:** register a Shell workflow that uses the AWS CLI to inspect and start or stop a scoped group of lab EC2 instances. Configure weekday checks at 08:00 and 18:00 with a separate time zone on the `IaCStack`. The controller owns the schedule; the workflow evaluates the current window and the actual power state before acting. Verify both transitions, a no-op when already converged, and suspension of scheduled checks through the stack. Use scoped credentials and guard against changing instances outside the lab group. AWS CLI is one reference executor, not a controller dependency. This example is planned after release and is not a release gate.

### Planned: troubleshooting and traceability demos

Plan these as short operator walkthroughs and videos, not as release gates. Use disposable fixtures and redact credentials, raw state, sensitive plans, and logs before publishing. Present existing commands as the starting point; demonstrate new trigger fields, CLI behavior, or telemetry only after validation on the release being shown.

1. **What happened to my stack?** Introduce a reversible failure in a lab workflow after a review artifact has been produced. Start with `kubectl iacstack status "$STACK" -n "$STACK_NS"`, the stack details and matching Kubernetes Events. Capture the attempt sequence and the recorded Workflow namespace, name and UID; verify the UID before following the Workflow. While this is still the current attempt, use `kubectl iacstack steps "$STACK" -n "$STACK_NS"`, then `kubectl iacstack logs "$STACK" -n "$STACK_NS" --node "$NODE_ID"`. Retrieve the exact plan or report if that node emitted it with `kubectl iacstack artifacts "$STACK" -n "$STACK_NS" --node "$NODE_ID" --artifact "$ARTIFACT"`; show `kubectl iacstack plan "$STACK" -n "$STACK_NS"` separately while a review is pending. Preserve the failed attempt reference before retrying. Fix the lab cause, confirm the old execution is no longer running, then follow the supported retry path or submit corrected intent and review any fresh approval before a write. Finish with a verified result, not just a green Workflow.
2. **Which stacks need attention?** In the namespaces the operator can read, start with `kubectl -n "$STACK_NS" get iacstacks -l team=platform -o wide` and group the results by condition, phase and reason. Show one pending human approval, one drift case and one failed attempt; check the recorded gate because waiting alone does not prove approval is pending. Correlate `status.execution.trigger` and the exact attempt with `status.lastReconcileRequest` for an accepted on-demand request; compare a cron-triggered `DriftCheck` with the configured schedule and the execution timestamp. Try the documented metrics such as `iacstack_drift_pending`, if the lab exposes them, as a fleet signal rather than an audit trail. Trace the attempt across status, Events and logs; only add a distributed trace view if the demo environment actually emits one.

Use the [troubleshooting guide](../website/content/docs/operations/troubleshooting.md) for object identity, Events and log correlation, the [trigger guide](reconciliation-triggers.md) for request acknowledgement, and the [operational metrics notes](operations.md#observabilidade-operacional) for supported series and caveats.

## Reusable workflow templates

Adoption should not require writing an Argo Workflow from scratch. Ship runnable reference templates alongside the hands-on guides, with one documented extension path for teams bringing their own workflow.

- **Terraform and OpenTofu:** build on the existing examples. Reuse the same execution-contract and reporting steps where practical, while preserving tool-specific runner, plan, apply, state and artifact handling. Keep direct, manual-approval and policy-governed paths easy to find and run.
- **Ansible:** provide a minimal reference template and an OPA-governed example after validating the local pilot. Resolve and validate targets, inspect without writing, then execute and verify only when needed. The governed template sends OPA a structured summary of targets, environment, observed deviation and proposed correction. Demonstrate automatic remediation, a manual approval gate and policy denial. OPA evaluates the policy; the workflow enforces it. Do not pass Ansible output off as a Terraform plan or assume the existing IaC Policy Gate CLI accepts it.
- **Bring your own steps:** document the replaceable inventory, checks, policies and execution steps; keep execution identity, authorization (when enabled) and terminal status reporting intact. Show how to register an alias, run the example unchanged, and replace one step using the documented contract. Keep the references readable and avoid a single template with tool-specific branches for every engine.
- **Acceptance:** someone new can run a starter template, identify where the approval and result are reported, and adapt one of their own steps without controller code changes. For Ansible with OPA, verify denied and pending-approval runs do not write, and verify an approved run acts only on the reviewed target and change.

## Advanced scenarios: after the current validation roadmap

These demos follow validation of the existing roadmap. They are not release gates or claims of shipped support. Capture what an operator starts with, the decision they can see, and the evidence that the workflow stayed within scope.

1. **Adopt an existing Terraform stack without recreating resources.** Bring a versioned module, an existing state backend and a compatible workflow. Verify state identity and exclusive ownership, stop the previous executor before handing over control, and require a first plan with no infrastructure changes. Then demonstrate one small, reviewed change through the IaC Stack. The demo answers: can a team adopt it without rewriting everything?
2. **Handle an emergency change without immediately undoing it.** Make a controlled manual change to a disposable resource. Demonstrate an approved observe-only policy during the incident, with other writers accounted for. Afterward, either incorporate the change into Git or approve a fresh plan to revert it. Change the target or intent while a plan is waiting and verify that the stale approval cannot authorize a write. The demo answers: can emergency access coexist with auditable reconciliation?
3. **Roll out a fleet change in small batches.** Use a workflow to update a small first batch, check health and only then release the next batch. Inject a failure in the first batch and verify that the remaining machines were not touched; report results per target. The workflow owns batch sizing, health checks and the stop rule. The IaC Stack governs and tracks the execution. The demo answers: can operators make progress without risking the whole fleet?

After recording the evidence, consolidate these with the earlier walkthroughs into a short adoption story. Prefer demos that show a concrete operator problem and a verified outcome over a list of integrations.

## 3. Event-driven Day 2, experience and adapters

- **Events and actions:** start with Kubernetes dependency readiness as an event source and reuse the existing request, queue and approval path. Deduplicate events, preserve concurrency limits, and apply maintenance windows where needed. Keep continuous reconciliation separate from one-off actions. Add scoped shell/CLI start-stop and remediation recipes, and add external event sources only for concrete use cases.
- **Backstage:** RFC-004 first public delivery includes catalog, read views, history, topology and authorized actions via existing API/RBAC after validating the read path. The POC's preview does not establish live integration. Port is a later integration.
- **MCP:** RFC-006 starts with read-only diagnostics via structured API/CLI and then qualifies opt-in reconciliation and OnDemand requests in the first public delivery; never directly mutate infrastructure, edit GitOps manifests or approve changes.
- **In-cluster adapters:** Argo Workflows remains the reference. Add Tekton with a pilot adopter and evaluate a lightweight Kubernetes Job adapter for simple runs. GitHub Actions and GitLab CI remain clients or triggers, not controller executors. Preserve the execution contract and workload identity across adapters.

## Release versioning

The project is pre-1.0. See [the current release](https://github.com/iacstack/iac-stack-controller/releases/latest) for version-specific changes and packages. Future previews use an explicit `alpha.N`, `beta.N` or `rc.N` suffix.

Git tags, GitHub Releases, and the controller, OpenTofu runner, and Terraform runner image tags in GHCR use the same `vMAJOR.MINOR.PATCH` form, with no leading zeros in the numbers. The Helm chart uses the corresponding SemVer without the `v` prefix (for example, `0.1.0-alpha.1`), and `appVersion` records the Git tag. The Kubernetes API version, such as `v1alpha1`, tracks the resource schema separately.

[Helm chart](../charts/iacstack-controller/) · [Planned evolutions](planned-evolutions.md)

The release procedure and community governance now live in [RELEASE_PROCESS.md](../RELEASE_PROCESS.md) and [GOVERNANCE.md](../GOVERNANCE.md). Distribution review and independent acceptance remain prerequisites for public announcement.

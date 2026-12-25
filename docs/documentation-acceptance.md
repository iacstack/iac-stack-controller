# First-time user acceptance

Record release, site revision, engine, commands and actual results. A green Hugo build is not a functional acceptance test.

| Scenario | Evidence | Status |
| --- | --- | --- |
| Product understanding | Go operator, CRD, API-first, responsibilities | Pending independent review |
| Historical: Helm clean install, both engines | [v0.1.1 public consumer acceptance](https://github.com/iacstack/iac-stack-controller/actions/runs/49860831899) | Passed |
| Historical: OPA and native Argo approval/rejection | [v0.1.1 public consumer acceptance](https://github.com/iacstack/iac-stack-controller/actions/runs/49860831899) | Passed for auto-apply, denial, manual rejection and approval. Managed terminal approval is separate. |
| Custom alias and runner | New stack, custom image, CLI signals | Pending |
| Pipeline migration | Isolated state, no-change, controlled update, one writer | Pending |
| Workspace integrity | Saved plan, token and no apply on mismatch | Pending |
| Platform integration | GitOps/portal path and security boundaries | Pending independent review |
| Historical: published-package drift remediation | [v0.1.1 public consumer acceptance](https://github.com/iacstack/iac-stack-controller/actions/runs/49860831899) | Passed in Kind with both engines. |
| Upgrade from v0.1.0 to v0.1.1 | [Accepted release bundle](https://github.com/iacstack/iac-stack-controller/actions/runs/49851679971) | Passed in Kind with both engines; existing CRDs, stacks, managed resources and backend state were preserved, and a subsequent reconciliation succeeded. |
| Published-package EKS integration | Separate pre-package EKS homologation | Not verified against the final OCI digests. |
| EN/PT rendering | Links, diagrams, desktop/mobile navigation | Pending |

For v0.5.0, distinguish the exact packaged acceptance from the earlier [Kind engineering snapshots](design/evidence/rfc-002-003-kind-20261223.md). Stock40 is **40/40** (20 per engine, source edbb); Default42 is **42/42** (21 per engine, source c0). These are different snapshots. The 14 embedded governance checkpoints are part of Default42, not another 14 cases to add. Both snapshots use Kind with Terraform and OpenTofu. EKS is **NOT_RUN/deferred** for v0.5.0; these results make no production or AWS qualification claim. See the [release qualification guide](release-qualification.md) for the separate same-bundle install/upgrade/rollback acceptance.

Development E2E complements but does not replace consumer tests against published artifacts.

## Automated acceptance

Run the **Documentation consumer acceptance** workflow after publishing public packages and the site. It uses the public Helm chart, published images and downloaded site manifests in a fresh Kind cluster for each engine. It verifies create/update, auto-apply, denial, rejection and approval. Checkov tests an unencrypted and encrypted plan; Infracost requires an explicitly enabled authenticated scan. Passing plan-only checks does not prove full Argo integration. Record the run URL, engine and version; do not mark pending cases as passed.

## Existing Kubernetes and EKS acceptance

Repeat the released consumer cases on an authorized existing Kubernetes sandbox without changing the chart or CRD. Record Kubernetes and Argo versions, node architecture, registry access and StorageClass. A separate EKS test must verify runner workload identity, AWS provider, separate S3 state backend with native locking, S3 artifact upload/download and saved-plan integrity without a shared PVC, resource creation/update/teardown and drift; check the exact AWS account and region before applying. Kind passing does not certify these integrations. The separate EKS homologation used pre-package lab builds, not the final v0.1.1 OCI digests.

## Adoption reformulation — additional release gates

These gates supplement the existing consumer workflow; they are **pending** until tested against the exact candidate artifacts. Do not repurpose the v0.1.1 result or the v0.5.0 development matrix as proof of the new first-user flow.

| Gate | Environment | Required evidence |
| --- | --- | --- |
| Fresh install | Clean Linux/WSL client; other supported platforms separately | No source checkout, Go, local build or preparatory scripts; installed CLI discovered by kubectl, help/version and operator commands work. |
| Manual first | Kind, then EKS | Versioned single workflow manifest per scenario; first stack waits for managed gate; plan/artifact retrieval, correct-plan approval, Apply and resource verification. No direct bootstrap mutation prerequisite. |
| Negative approval | Kind and EKS | Separate rejection, wrong/stale plan, expired gate and unauthorized identity cannot authorize Apply; prove target unchanged. |
| Compatibility | Kind/EKS as applicable | Direct and OPA still work; explicit allow/deny/manual outcomes; controller, CRDs, runner, CLI and downloadable manifests match candidate. |
| Identity and claim | Kind and EKS | Minimal runner RBAC, claim fails safely when missing; observer and approver roles do not need mutation of workflow status. |
| State and artifacts | Real EKS | Same quickstart runner identity, private S3 state and artifact locations, scoped IAM, native lockfile contention and release, artifact upload and authorized retrieval. |
| AWS least privilege | Real EKS | Plan, managed approve, Apply, no-change plan and governed teardown of security group; actual deny checks for unauthorized prefixes/resources. No FullAccess fallback. |
| Cleanup | Kind and EKS | Dispose only lab-owned resources; verify target absence, state/lock disposition, artifact retention and IAM teardown; explain Retain. |
| Documentation | CI and fresh user | EN/PT parity, Hugo preview, links and copied commands against the same published artifacts. Record deviations as failures rather than improvising. |

For EKS, derive actions from the specific provider/module, backend and artifact configuration. Scope S3 ListBucket to the required prefixes; restrict state GetObject/PutObject to its key and lockfile GetObject/PutObject/DeleteObject to its .tflock key when native locking is used. Allow deletion of other artifacts only when required by the configured lifecycle. Verify SG describe, create, rule changes, tagging and deletion for the actual module; scope resources, tags and VPC/region where supported. If SSE-KMS is used, validate the required key permissions. IAM simulation, local tests and review alone cannot close this gate.

### Day-2 regression gates

| Area | Coverage required before changing the published instructions |
| --- | --- |
| Drift scheduler | Enable/change/disable interval and retry policy without an unnecessary GitOps run or interruption of a valid pending gate; restart recovery, concurrent triggers and hash migration. |
| Drift outcomes | No drift, real out-of-band change (EKS), managed approve/reject, Direct/OPA contracts, read-only check where supported. Record trigger, sequence, attempt and result separately. |
| Individual requests | Exact preconditions/idempotency; allowed/invalid overrides; concurrent requests; failure before/after Apply; real spec edit; no redundant base reconciliation for equivalent NoChanges; restart and version compatibility. |
| Diagnostics | Pin request/Workflow identity, inspect earlier failed steps under retention and RBAC, distinguish sequence/attempt and reconcile slot vs individual request. |

Record the accepted source, exact artifact versions/digests, workflow run URL, sanitized status/plan evidence and cleanup for each environment. The current v0.6.0 field observations showed a legacy manual gate, drift scheduling and a no-override RunRequest with a matching runner; they did not close the gates above. The delivery cycle remains the authoritative release process.

### Documentation-only versus engineering

Documentation may describe current behavior, compatibility limits, the recommended journey and acceptance criteria. Engineering must deliver and qualify the managed first-run templates, portable CLI distribution, versioned assets, scoped IAM, scheduler/hash fix, registry and history changes before documentation presents them as available. Final publication follows the existing release gates; a draft documentation PR or a green Hugo build is not product homologation.

The [EKS Manual-first consumer recipe under development](design/eks-manual-quickstart.md) captures the precise target step order and field-discovered blockers. Use it to implement and qualify the simplified published examples; it is not release evidence.

# First-time user acceptance

Record release, site revision, engine, commands and actual results. A green Hugo build is not a functional acceptance test.

| Scenario | Evidence | Status |
| --- | --- | --- |
| Product understanding | Go operator, CRD, API-first, responsibilities | Pending independent review |
| Helm clean install, both engines | [v0.1.0 acceptance in Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/47556798873) | Passed |
| OPA and native Argo approval/rejection | [v0.1.0 acceptance in Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/47556798873) | Passed for auto-apply, denial, manual rejection and approval. Managed terminal approval is separate. |
| Custom alias and runner | New stack, custom image, CLI signals | Pending |
| Pipeline migration | Isolated state, no-change, controlled update, one writer | Pending |
| Workspace integrity | Saved plan, token and no apply on mismatch | Pending |
| Platform integration | GitOps/portal path and security boundaries | Pending independent review |
| Lifecycle | [v0.1.0 drift remediation in Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/47556798873) | Drift passed; failure, destroy, upgrade and uninstall of this exact distribution are not established by this run. |
| EN/PT rendering | Links, diagrams, desktop/mobile navigation | Pending |

Development E2E complements but does not replace consumer tests against published artifacts.

## Automated acceptance

Run the **Documentation consumer acceptance** workflow after publishing public packages and the site. It uses the public Helm chart, published images and downloaded site manifests in a fresh Kind cluster for each engine. It verifies create/update, auto-apply, denial, rejection and approval. Checkov tests an unencrypted and encrypted plan; Infracost requires an explicitly enabled authenticated scan. Passing plan-only checks does not prove full Argo integration. Record the run URL, engine and version; do not mark pending cases as passed.

## Existing Kubernetes and EKS acceptance

Repeat the released consumer cases on an authorized existing Kubernetes sandbox without changing the chart or CRD. Record Kubernetes and Argo versions, node architecture, registry access and StorageClass. A separate EKS test must verify runner workload identity, AWS provider, separate S3 state backend with native locking, S3 artifact upload/download and saved-plan integrity without a shared PVC, resource creation/update/teardown and drift; check the exact AWS account and region before applying. Kind passing does not certify these integrations. Acceptance against the final v0.1.0 packages on an existing cluster or EKS remains separate from the Kind run and from the prior alpha.3 qualification.

# Controller delivery cycle

Start from a clean checkout of the selected revision. Record the product SHA and tree, harness SHA, previous published version and approved scope in the cycle record. Maintainers own G1 (scope), G2 (distribution of identified bytes) and G3 (changes to the process). Keep private reports in approved storage. Use the [ADR index](adr/README.md) and the [execution contract](iacstack-execution-contract.md).

| Phase | Entry and completion |
|---|---|
| Triage | Identify the user operation, affected contracts, reproducer and responsible repository. |
| Design | Read the relevant decisions and their successors. Bind acceptance criteria, engine/tool/provider coverage and exclusions to the human G1. |
| Implement | Open a focused PR. Path routing selects Go, schema, Helm, docs, release controls and applicable security checks. An unknown runtime input retains the conservative route. |
| Qualify | Freeze the candidate. Build the matrix below. Record PASS, FAIL, BLOCKED, SKIPPED or NOT_RUN for each selected assertion. Return functional failures to Implement with the failing input. |
| Document | Verify bilingual rendered pages, CLI examples, upgrade, support limits, links and provenance. Compare the documented product inputs with the frozen tree. |
| Publish | Use **Controller release** on protected main. Accept the exact chart, OCI layouts and packaged CLI. Record human G2, promote those bytes, verify anonymous consumption and Latest, then publish the official documentation. |
| Improve | Compare selected jobs, elapsed time and saved reruns against the previous cycle. Propose a scoped change with evidence, acceptance tests and G3. |

## Manual distribution for v0.8.5

Use [Publish Controller 0.8.5](../.github/workflows/release-085.yml) on protected main for this version. Keep the original run open during review.

1. Dispatch with `version=v0.8.5` and an empty `packet_sha256` to confirm the Kind-only scope (G1). Inspect the PR checks and the selected product inputs. The build runs once on ephemeral hosted disk with read permissions. It checks source, notices, upstream inventory, image provenance, scanner results and six CLI archives.
2. Review the six offline generator profiles and the additional NGINX template. The packaged acceptance job uses the loaded Linux images, packaged chart and plugin in disposable Kind clusters. Argo covers approval, NGINX replica drift and an OpenTofu ServiceAccount. Tekton runs provider-free typed plans with both base runners. The extended Tekton Quickstarts require additional tools. Neither the offline profiles nor the Kind tests establish cloud acceptance.
3. Check the previous v0.8.0 chart and images by digest, the seven CRD UIDs, stack and resource identities, and PVC state across upgrade, rollback and restoration. The rollback test uses legacy stacks before enabling the new fields.
4. Download only the sanitized `review-085-ATTEMPT` metadata and verify the SHA-256 of `review-085.json`. Inspect the exact digests, source, notices, security, acceptance, cleanup and documentation. If approved, the same maintainer dispatches the same workflow on the same main revision with `version=v0.8.5` and that exact `packet_sha256` (G2). This approval run only records the decision. The original job waits up to 90 minutes and rechecks the bundle before export.
5. The publication job verifies the transport, publishes corresponding source first, checks anonymous downloads and publishes Latest. Retry a transport failure using only the failed publication job while its approved artifact remains available. After verifying Latest, dispatch Documentation on main with `publish=true` and check both languages.

## Manual distribution for v0.8.0

The maintainer can dispatch **Publish Controller 0.8.0** on main by typing the exact version. This one-version path accepts manual Quickstart qualification in place of the private evidence packet. It does not certify other suites or integrations. The input tree check binds runtime, build and licensing files to the tested product at b2720a2. The release tag identifies the integrated main revision, including the bilingual Tekton examples.

The read-only job builds the source, images, Helm chart and six CLI archives on a hosted runner. It verifies inventories, notices, build provenance, the packaged controller scan and offline generation for both engines on three profiles. Only verified public distribution files are retained for one day. The publication job checks the complete file index, uploads CLI assets to a draft, verifies source availability before copying images and chart, and checks anonymous downloads before marking Latest. Retry a transport failure by rerunning only the failed job while its artifact is available. Never replace an existing tag with different bytes. After checking Latest, publish the bilingual site with the Documentation workflow.

The private process below continues to apply to other versions.

## Qualification and invalidation

| Change | Evidence required |
|---|---|
| Editorial or release-control only | Render affected pages, exercise the offline gate, scope classifier and contract fixtures. Verify the release plan and receipt binding. |
| Shared controller/API | Exercise affected lifecycle, failure, governance, idempotency, RBAC and CLI assertions across Argo/Tekton and Terraform/OpenTofu. Record the shared assertion once and reference each environment where its preconditions actually hold. |
| Adapter | Exercise native Argo Workflow observations or Tekton PipelineRun/TaskRun/CustomRun results, cancellation, claims and approval. Include a common-contract control on the other adapter. |
| Runner/tool | Exercise the changed binary with isolated backend, plan, apply and verification. Pin binary, runner config and digest. Qualify plan format and engine-specific behavior separately. |
| Cloud identity, IAM, remote backend, networking, cloud resource or provider claim | Use the approved EKS sandbox. Run selected cases sequentially on one healthy session. Isolate state, namespace and identity for each case. Retest the failing assertion after diagnosis. Complete down, live inventory and absence verification. |
| Cloud outside release scope | G1 may set `cloudScope` to `{"decision":"out-of-scope","reason":"<specific unchanged provider inputs and support scope>","providerInputsChanged":false}`. Otherwise the normal gate requires Kind and EKS. Preserve earlier evidence with its original environment. |
| Distribution | For every new package, run four clean install combinations and both legacy Argo upgrade/rollback tool cases with the published baseline. Verify CRDs, state lineage, UID, observed configs, packaged CLI/chart and cleanup. |

A runtime or general E2E harness PR selects the small Kind smoke profile. The full 12-job qualification remains available from the scheduled or manually dispatched Kind workflow. Run affected scenarios during qualification before granting release evidence.

Use `python3 -B tests/e2e/parity/suite.py inventory --execution-engine argo` or `tekton` to enumerate the actual native catalog. Select the manual `kind-parity.yml` regression per engine/tool or use the suite's `--scenario` filters. The benchmark is separately selected. The source-qualification receipt records the checked-out SHA. Keep the historical v0.5 upgrade probe tied to its genuine baseline. For EKS, the protected session workflow and provider fixtures used in v0.6 live on the sandbox branch. Inspect the candidate/tree pin and OIDC trust before dispatch. [Qualified EKS harness](https://github.com/iacstack/iac-stack-controller/tree/1ae2e1d3b7a6685e4ca3dce79d445722ad714037/tests/eks)

Record case ID, environment, engine, tool, native operation, expected and observed outcome, SHA/tree, workflow/run/job/attempt, receipt hash, cleanup and any retest. Reuse requires matching relevant source, fixture, dependency and execution inputs. A changed fixture invalidates its assertions. A changed product input invalidates affected source evidence. A changed manifest, image, chart, CLI or distribution model requires renewed artifact review. The gate verifies scoped EKS logs, including individual PASS cases from partially failed runs only with proven isolation and cleanup. [Evidence contracts](release-normal.md)

## Official build and private storage

For v0.9.0 the [version-specific procedure](delivery-workflows.md#controller-v090-on-github)
takes precedence once approved. The shared runner group and volume below
apply to historical private releases.

Use `.github/workflows/release.yml` on protected main. Before enabling it, the organization must authorize a private Linux release volume and restrict the `controller-private-release` runner group to this exact main workflow. Use a clean isolated executor per job with the same protected volume mounted. The `controller-release` environment must restrict deployments to protected main. Prepare git, gh, Linux/amd64 Docker with buildx and loopback registry access, Helm, ORAS 1.2.3, jq, Python 3.11+ and the candidate's source/tool dependencies. Verify space for source, OCI layouts, extraction and acceptance. Configure `CONTROLLER_RELEASE_STORE` as the canonical absolute private path and set `PRIVATE_RELEASE_STORE_APPROVED=true` only after reviewing access, persistence, retention and isolation. Public-repository PR jobs must have no access to these runners or the mount. An unavailable private store blocks packaging at selection. The workflow provisions no infrastructure.

The protected mount contains `<version>/<candidateSHA>/` owned by the release job, mode 0700, outside the checkout. Keep per-candidate ACLs, backup and write-once retention of frozen payloads and reports. Put the reviewed qualification.json and hash-addressed reports there. The collector can assemble these from existing selections. Keep the Trivy archive matching the candidate's security workflow under `tools/trivy_<version>_linux_amd64.tar.gz`. Tools, reviewer access and a private acceptance environment are operator prerequisites.

```bash
# VERSION is the proposed stable SemVer. G1 on reviewed main selects the SHA and tree.
gh workflow run release.yml --ref main -f version="$VERSION" -f phase=stage
gh workflow run release.yml --ref main -f version="$VERSION" -f phase=prepare-acceptance
gh workflow run release.yml --ref main -f version="$VERSION" -f phase=scan-controller
# Complete the private installation/upgrade checks and deposit their actual receipts,
# security.json and documentation.json in the candidate directory.
gh workflow run release.yml --ref main -f version="$VERSION" -f phase=packet
# Review the sanitized packet and private evidence. Integrate the product and G2 on main.
gh workflow run release.yml --ref main -f version="$VERSION" -f phase=promote -f packet_sha256="$G2"
```

Inspect the result of each run before the next dispatch. Stage writes source, licenses, notices, SBOM/provenance in the OCI layouts, chart, inventory and a producer receipt bound to the official job and attempt. Its existing-bundle guard prevents a second build. Each subsequent phase checks producer identity. Prepare-acceptance loads and verifies the accepted bytes. A disposable acceptance executor must import those same layouts from the volume and verify actual running configs. Use the fields in the evidence contract for the human review. Keep the sanitized `packet` and exact packet hash in the main G2 decision, plus the actual product squash when required. Source delivery precedes registry promotion. Anonymous OCI/CLI/Helm reads precede Latest. Check the public release, tag and docs content after Pages deployment.

Recover from a failed scan, acceptance or transport by retaining the private directory, diagnosing the failure and dispatching the affected phase. If packaging stops after writing a partial bundle, retain that attempt and obtain a new reviewed staging location before building a replacement. A failed gate cannot grant publication. If a publication response is lost, first read existing registry tags, Git tag and Latest. The publisher compares existing digests and rejects collisions. Never rewrite a released tag. The original v0.6 receipts and workflows at their recorded commits remain historical evidence.

## Operator references and coverage

| Entry | Inputs and observed boundaries |
|---|---|
| Quick PR | The historical G2 PR selected seven validation families (Go, schema, Helm, docs, workflow lint, security and images). The process-only route selects one offline job, plus routing and the aggregate CI result. Compare the same paths with `.github/ci/scope.py` on the two revisions. Runtime, security, install and website paths keep their own checks. |
| Native Kind | The imported inventory lists 21 common Argo cases and 34 Tekton entries, including native extensions and prerequisites. These counts describe available entries. Record the cases actually selected and completed. |
| EKS sandbox | The v0.6 lab ran 25 Tekton and 17 Argo cases per binary. Keep the protected lab workflow and its IAM binding together. Scope the next qualification from changed contracts and provider risks. |
| Historical release | The four previous publication dispatchers direct operators to `release.yml`. Historical workflow definitions, decisions and their tests remain accessible at the original commits. |
| Release storage | Set `PRIVATE_RELEASE_STORE_APPROVED` as a repository variable for selection. Set `CONTROLLER_RELEASE_STORE` on the protected environment. Set up the group restriction before enabling selection. Each job needs a clean Docker daemon and workspace. |
| Evidence inputs | Run `release-gate.py collect-eks --candidate /path/to/frozen --private /path/to/version/sha --version "$VERSION"` against existing runs to assemble the pre-build qualification record. For an explicitly approved Kind-only scope, provide the verified Kind rows and empty `eksCleanup`. The private acceptance environment runs its checks with the packaged chart, runner and CLI and deposits hash-addressed reports. |
| Public docs | After verified Latest, check the bilingual preview and merge the documentation PR. Dispatch `gh workflow run documentation.yml --ref main -f publish=true`. Verify the homepage, installation, migration, engine requirements, API, license and language links at the official domain. |


## Controller stable distribution from v0.8.7

For v0.9.0 use the [separate digest review](delivery-workflows.md#controller-v090-on-github).

For other stable versions use [Hosted Controller distribution](delivery-workflows.md#hosted-distribution-from-v087)
for qualified stable main revisions. The maintainer dispatch publishes each
successful OS pair directly. The older private workflow, per-packet G2 and
live disk instructions below apply only to their historical routes.

## Historical native distribution for v0.8.6

Use the ordinary private workflow above. The v0.8.5 hosted dispatcher remains bound to its own release. Review the workflow changes under G3. Record G1 on protected main in `licensing/release-scopes/<version>.json` with the selected SHA and tree, previous version `v0.8.5`, `platforms` in order `linux/amd64`, `linux/arm64`, all six CLI platforms and explicit unchanged-provider cloud exclusion. Keep the required Kind Argo and Tekton cases for Terraform and OpenTofu, four packaged installs and both Argo upgrades and rollbacks from the published AMD64 baseline. Pull request previews do not approve scope or delivery.

For v0.8.7 use the published v0.8.5 baseline. The suspended v0.8.6 is not an intermediate upgrade. The release input controls all image labels, CLI names, source pairing and both Helm package version flags. Verify the actual package with `bash .github/ci/check-native-chart.sh iacstack-controller-0.8.7.tgz v0.8.7` and compare the tag with the verified controller index. Record the prepared Terraform and OpenTofu binary hashes separately from installed files.

Provision restricted X64 and ARM64 Linux workers with separate disposable Docker daemons and the same approved private volume. Both need Buildx, skopeo, ORAS, Helm, kubectl, Kind, jq, Go and Python 3.12 with PyYAML. Place the reviewed Argo chart under `tools/argo-workflows-2.0.20.tgz` on the volume. The harness checks its hash. Preserve the pinned Trivy archive and [corresponding source inputs](../licensing/native/README.md).

1. Stage builds each platform on its own CPU. Both producers must have the same scope, revision, workflow run and attempt. Assembly retains the original manifests and proofs in four OCI indexes. Keep the source verification receipt, eight installed inventories and private layouts together.
2. Prepare acceptance loads those layouts on each CPU. Check the native reports, CLI and chart hashes, Kind cleanup and runtime Ansible fixture. Complete the ordinary packaged and CLI cases as well.
3. Scan both controller configs. Include the AMD64 receipt in `security.images.controller` and the ARM64 receipt in `security.controllerArm64`, with each raw Trivy JSON under its report hash. Keep all mandatory code and image findings checks.
4. Review the resulting packet and the two `nativeAcceptance` hashes. G2 must identify this packet. Promote source before binaries, verify anonymous reads of all eight configs and the chart, then verify Latest and the CLI assets.

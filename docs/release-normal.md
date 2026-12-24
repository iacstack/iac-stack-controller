# Normal release path

One version-independent gate; no change to runtime code or frozen candidate. The old v0.4/v0.5 workflows and their exact evidence remain historical; do not select them for a new version. Existing license text, notices, source delivery and actual-artifact inventory checks are mandatory.

## One release, two human decisions

1. Design approves G1 scope, exact candidate SHA and tree, previous published baseline and case IDs. Use the actual scenario catalog: Kind/EKS × Argo/Tekton × Terraform/OpenTofu, not a fixed number of jobs. Include both engines/tools in clean packaged installs; upgrade/rollback from the actually published previous baseline (do not invent older Tekton support).
2. Qualify frozen source. Complete Kind, use the same EKS session for test/retest, then down and verify scoped cleanup. Record individual successful cases and their true run/job/attempt, harness SHA and report hash. Reuse source-correspondent runs; only explicit workflow/test harness paths may differ. For an independent EKS harness branch, verify the exact immutable lab workflow pins and checks out the frozen candidate SHA/tree separately (the tested product SHA is not the lab branch SHA). A changed executable, build input or unknown path requires new evidence.
3. Stage privately exactly once using the same source, with the existing build, corresponding source archive and verified image/notice/upstream inventory. Do not upload the bundle to public Actions. If a shipped dependency changed, refresh only the affected inventory and upstream source conditions; do not substitute the old release's approval.
4. Accept those exact artifacts: install, upgrade/rollback with preserved identity, existing security thresholds and document review. Place real reports in the private store; do not use the fixed v0.5 harness against an arbitrary new release. The Qualification/Documentation agents supply the current scenario receipts.
5. Review one sanitized packet and grant G2 for **that packet and version/source/tree/manifest**. Review actual payload and notices, applicability of upstream conditions, evidence/security/cleanup and document results. Standing own-material rights and free self-hosted distribution facts are retained while unchanged; no repeated rights investigation for unchanged facts. No blanket approval for changed model or upstream terms. Source distribution is authorized specifically in G2; it is copied first and anonymously downloaded/validated before any binary publication.
6. Promote same staged bytes/digests; no rebuild. Verify anonymous package pulls and downstream consumer acceptance, then draft GitHub release targeting the exact source (only if contained in main), confirm notes/CLI/chart/version, and publish Latest under authorized scope. Never overwrite tag or rewrite historical grants. Promotion retry uses the same stage and approval; investigate changed/absent evidence instead of generating a replacement.

## Entry point (explicit private environment)

Use a trusted isolated Linux release computer/job with the existing build, Docker, Helm, Kind, ORAS, Git/GitHub CLI tools and reviewed source/receipt access. Give it an **already authorized**, persistent private working folder, owned by the operator and mode 0700, separate from either checkout. Do not choose public repository Actions artifacts for binary staging. Private storage/runner provisioning and access must be separately verified; this change neither provisions nor grants them. Local/private job disk is sufficient if retained through acceptance/review/promotion. Never use a runner that executes untrusted PRs for this work. Keep raw reports, tokens and logs private.

Keep a clean control checkout of the reviewed main and a clean separate exact candidate checkout with sufficient history for source correspondence. Store actual evidence in `PRIVATE` below; no source changes are needed to record G1/G2. The candidate may be merged through normal release review only after qualification; promotion requires its source to be in trusted main. No release step starts or destroys EKS.

```sh
# Example shell variables; substitute approved exact paths/version.
CONTROL=/path/to/control-main
CANDIDATE=/path/to/frozen-product
PRIVATE=/path/to/approved-private-stage
VERSION=vX.Y.Z
release() {
  python3 -B "$CONTROL/.github/ci/release-gate.py" "$1" \
    --candidate "$CANDIDATE" --private "$PRIVATE" --version "$VERSION"
}
release preflight  # static legal inputs and approved exact scope; no publish
# After real Kind/EKS evidence + cleanup, place qualification.json and hash-addressed reports.
release stage      # private bundle and producer index; refuses rebuilding existing stage
# Accept this bundle; place acceptance.json, security.json, documentation.json and reports.
release packet > "$PRIVATE/review-packet.json"
# After maintainer review record on trusted main, update ONLY the clean control checkout.
release authorize  # read-only proof; no credentials to publish needed
# ONLY after explicitly authorized G2 and with approved registry credentials:
# release promote  # exact OCI source-first copy; no rebuild or Git tag/release
```

The `stage` phase reuses the existing package script and actual-artifact verifier. If current upstream/base contents do not match reviewed source/notice inventory, it fails closed; keep the failed job private, determine the delta and review it. `packet` independently verifies local OCI/source/archive checks, every staged file, exact source/review scope and report hashes, real successful qualification run and job metadata, cleanup, package acceptance and scanner results. `promote` requires the trusted current-main G2 record and rechecks the stage before copying. A partial copy may be retried only if existing registry tags have exactly the intended digest. It writes a private promotion receipt and verifies anonymous manifest access. It does **not** create a tag, draft or Latest, nor replace full anonymous package/consumer verification.

## Minimal evidence format (no raw reports in Git)

The two human decision files live separately from the frozen executable source on reviewed main: `licensing/release-scopes/<version>.json`, and `licensing/artifact-reviews/<version>-<packetSHA256>.json`. Use canonical SHA-256 over the exact emitted packet bytes (including its final newline). Neither historical approval nor a local unmerged file suffices. Put every raw receipt/report byte sequence in `PRIVATE/reports/<sha256>`; the gate checks its content hash. The maintainer must review raw private reports against actual assertions, not accept claims based on shapes alone.

- **G1:** schema 1, gate G1, status approved, version, previousVersion, candidateSHA, candidateTree, distributionModel (`free-self-hosted-no-linked-paid-service-support`), qualification array of `{id, environment:"Kind"|"EKS", engine:"argo"|"tekton", tool:"terraform"|"tofu"}`, acceptance array of `{id, engine, tool, mode:"install"|"upgrade-rollback"}`. Exact IDs describe the approved actual cases. The ordinary gate requires both environments, engines and tools; any different declared support policy is a distinct maintainer decision requiring a reviewed gate change, never a skip.
- **Qualification** (`qualification.json`): schema 1, candidateSHA/tree, cases matching the approved IDs/group, each with status PASS, assertionsComplete/cleanupComplete true, reportSHA256, runID/runAttempt/jobID (positive integer), jobName, testedSHA; EKS also includes session and harnessSHA when its independent workflow pins the tested candidate. Separate eksCleanup array per actual session includes status PASS, cleanupComplete true, reportSHA256 and successful run/job/attempt/testedSHA and harnessSHA if independent. Receipt is the actual scoped teardown result, not just a test job with no evidence.
- **Actual artifact manifest** (`bundle/manifest.json`), **bundle-index.json**, **producer.json** generated privately by stage, not hand-crafted.
- **Packaged acceptance** (`acceptance.json`): common fields schema 1, status PASS, version, candidateSHA/tree, manifestSHA256. Case rows use G1 id/engine/tool/mode, status PASS, assertionsComplete/cleanupComplete true, exact digests object and reportSHA256. Upgrade/rollback rows additionally identify previousVersion, identityPreserved and rollbackComplete true. Use existing or current qualified harness at actual package versions; no reuse of source-only tests as package acceptance.
- **Security** (`security.json`): common fields, codeStatus PASS, codeReportSHA256; images map for all three images binding each exact digest, status PASS, critical and highFixable counts zero, reportSHA256 of actual Trivy JSON. Existing upstream notices/source checks still apply; a different security threshold or exception requires separate review, not falsified counts.
- **Documentation** (`documentation.json`): common fields, languages `["en","pt-br"]`, contractReviewed and upgradeReviewed true, reportSHA256 of actual review.
- **G2** review: schema 1, gate G2, status approved, unresolved [], packetSHA256; copy packet fields version, candidateSHA/tree, manifestSHA256, bundleIndexSHA256, scopeSHA256. Explicit true flags: legalInputsReviewed, actualPayloadAndNoticesReviewed, applicableUpstreamSourceVerified, distributionModelUnchanged, qualificationReviewed, acceptanceReviewed, securityReviewed, documentationReviewed, approveSourceThenBinary. A review on main must follow actual maintainer inspection; never auto-create approved records.

The gate is intentionally conservative: when the actual private producer/receipt or published source access is unavailable, stop, retain the staged bytes if safe, and identify the missing item. No fabricated approval, no blind retry, no public upload. The generic receipt adapter for the current EKS/packaged acceptance harness and any verified persistent runner storage are operational setup items, not new product prerequisites.

The offline `Verify ordinary release gate` workflow exercises fixtures without AWS or publication. [Detailed qualification](release-qualification.md), [package once](release-artifact-promotion.md), [licensing](licensing.md) and historical [release records](../RELEASE_PROCESS.md) retain exact historical scope.

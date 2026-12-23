# v0.5.0: build once and review the actual artifact

The `qualify` operation of **Release candidate bundle**, dispatched on `main`,
uses `441065d5efef9e6b9236f6c97954dec6258b4d0a` as the immutable product source.
The workflow/control-plane SHA is recorded separately. It does not put CI tools
or approval records into the product source tree, and does not change the
blocked product licensing record.

Dispatch with `operation=qualify`, `version=v0.5.0`,
`evidence_run_id=51326138605`, `kind_profile=full`; leave `candidate_sha` empty
for the fixed pin or supply that exact product SHA. Other evidence/profile
inputs are rejected rather than silently reused.

1. Check the fixed, real 12-job Kind baseline and exact-source core CI using the
   reviewed v0.5.0 correspondence checker. Its narrow source comparison is an
   explicit v0.5.0 scope decision, not generic evidence reuse. The historical
   `verify-kind` exact dispatch/branch/SHA route is unchanged.
2. Build the normal three OCI images, chart and paired source once on private
   Linux job disk. Actual image/source/notice verification remains mandatory.
   Run CodeQL/govulncheck on the product source and the existing Trivy threshold
   on the actual controller OCI artifact, without another image build.
3. Install that same bundle on Terraform/OpenTofu and upgrade the real v0.4.0
   baseline, including the supported quiescent legacy-fixture rollback. Native
   assertions and owned-resource cleanup must succeed in all four cases.
4. Only the scoped, rights-checked source publisher may publish
   `ghcr.io/iacstack/iacstack-controller:source-v0.5.0`. It removes its temporary
   credentials and verifies anonymous access to the exact source bytes. Unknown
   source rights/access or artifact mismatch stops the job.
5. Download `release-review-metadata-RUN-ATTEMPT` while the job waits. It contains
   only `approval-request.json` (pending) and `sanitized-checks.json`; no binary,
   archive, raw report, log, plan, state or credential. Review these actual
   digests/results and create a normal reviewed PR adding
   `licensing/artifact-reviews/v0.5.0-RUN.json` on `main`. No script creates an
   approved attestation. It must bind the product and workflow SHAs, run/attempt,
   source/manifest/four digests and actual verification/security/acceptance proofs.
6. The full `--release --artifact-review` guard checks that exact main record
   against the assets. Until it passes, the candidate bundle stays private and
   the job waits at most one hour. Failure/timeout does not authorize publication.
   Only after approval does it upload the distributable candidate bundle.
7. The next job verifies the successful producer job in the **same running
   workflow**, downloads that same artifact and checks its hash, rights and
   anonymous source before copying the digests to GHCR. It never invents a
   completed producer run or rebuilds a distribution artifact.

After the whole run succeeds, use the normal **Draft GitHub release** workflow
with its real run ID. For this profile the version tag targets the product SHA,
not the control-plane SHA. Public consumer acceptance and maintainer draft
review remain required before publishing/Latest. EKS is NOT_RUN/deferred under
the explicit v0.5.0 scope. Other releases and legacy paths retain their gates.

Raw diagnostics exist only on the ephemeral job runner. The metadata artifact
is available immediately, but does not preserve private diagnostics after the
runner is destroyed. A new attempt needs its own exact run-attempt attestation;
an older run's approval cannot authorize new artifacts.

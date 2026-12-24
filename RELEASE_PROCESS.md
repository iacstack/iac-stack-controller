# Release process

**Current operator entry point.** Follow the [Controller delivery cycle](docs/release-cycle.md) for PR routing, source qualification, the private Actions build, artifact acceptance, G2, promotion and documentation. Earlier release-specific commands below describe their original versions.

For new versions after maintainer adoption, use the [normal version-independent release gate](docs/release-normal.md). The existing version-specific examples and v0.4/v0.5 exceptions below retain their historical scope and are not authorization for another release. The normal gate uses the frozen executable source, private staged artifacts and separate G1/G2 records; it does not change the product contract.

This release process draws on the [Tofu Controller release process](https://github.com/flux-iac/tofu-controller/blob/main/RELEASE_PROCESS.md) and [Kubernetes project practices](https://github.com/kubernetes/kubernetes-template-project), adapted to IaC Stack Controller's release artifacts and validation gates.

For new release candidates, use the [manual qualification flow](docs/release-qualification.md) and [package-once promotion guide](docs/release-artifact-promotion.md). The legacy rebuild workflow below was used for [v0.1.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.1.0). Do not substitute it for promotion after testing a bundle.

## Versioning

Use `vMAJOR.MINOR.PATCH[-alpha.N|-beta.N|-rc.N]` for Git tags, GitHub Releases and images; the chart omits the leading v. Keep the chart's appVersion, documented release selection and example runner tags consistent. The CRD API version is independent. No silent breaking changes; explain alpha API changes explicitly.

## Contract compatibility policy

IaC Stack preserves its documented contracts across patch and minor releases even while the API is `v1alpha1`. Breaking changes are allowed only in minor releases, with prior notice and migration instructions; patch releases do not break existing contracts.

- **CLI:** Preserve existing JSON field names, types, and meanings in `kubectl iacstack status`. Add only optional fields. Rename or remove fields only under the minor-release rule above. Distinguish `Forbidden` from `NotFound`, return `0` for valid partial responses, and keep the documented meanings of exit codes `0`, `2`, and `5`. Consumers should tolerate unknown fields.
- **Helm and API:** Before promoting a packaged candidate, test an upgrade in Kind from the latest published non-prerelease version with an existing `IaCStack`. Verify the same stack UID, backend and state key, and a successful new reconciliation after upgrade. Record how the CRDs were checked and, if needed, updated explicitly in place by their owner. This gate covers that upgrade path, not arbitrary older versions.
- **Validation cadence:** The path-aware [PR workflow](.github/workflows/validate.yml) runs the Go suite, including CLI contract and golden tests, on changes to the CLI, Go API or controller code, dependency inputs, and other paths selected by the [CI scope rules](.github/ci/scope.py). Purely editorial PRs skip the Go suite. Record the [packaged upgrade evidence](docs/release-artifact-promotion.md) before release; a smoke test is not a substitute.

## Scoped v0.5.0 Kind-only qualification

Maintainer decision of December 23, 2026: **only v0.5.0** uses Linux/amd64 Kind qualification; EKS is deferred to a future Labs session and must be recorded as **NOT_RUN**, not passed. This replaces the cumulative EKS step for this version only. It grants no AWS/EKS, EC2/SSM or Ansible support claim and creates no automatic exception for another release.

- Freeze the final reviewed source, version and release notes. Keep the normal **full** Terraform/OpenTofu Kind profile and all 12 successful jobs on the exact candidate SHA/qualification branch accepted by the package guard. Alternatively, only the fixed v0.5.0 source-correspondence route in the [qualification playbook](docs/release-qualification.md#one-fixed-source-correspondence-route-for-v050) may bind the successful 12-job baseline to the candidate with unchanged production inputs and four fresh same-bundle tests. Local 40/42-case records and PR runs remain supporting evidence; they do not replace either explicit contract.
- Package once, then test those exact OCI/chart digests: clean install on both engines and upgrade from published v0.4.0 with an existing stack/resource/state, preserving UID, backend and state key and observing a successful new reconciliation. Verify all candidate CRDs explicitly, including RunRequest, without deleting/recreating existing CRDs.
- Exercise and record a supported controller/Helm rollback on a quiescent legacy fixture, preserving the resource/state identities. Record the exact starting/candidate/rollback artifacts and compatibility limits. Do not downgrade/delete CRDs, interrupt an active apply or claim automatic reversal of infrastructure. New v0.5-only definitions/requests are not evidence of compatibility with a v0.4.0 controller.
- Core CI, race/envtest, security scans, image smoke/SBOM/provenance, ownership, applicable project/third-party terms, notices and distribution review remain required. Preserve applicable source obligations and the existing paired-source/provenance checks; this scope decision creates no additional legal source duty under the project license and waives none of the existing technical checks.
- Link the scope decision, exact source/bundle hashes, install/upgrade/rollback, relevant browser result, cleanup and EKS NOT_RUN in sanitized release evidence. Exact-tree promotion, public pull/consumer checks and manual draft review remain required. Publish v0.5.0 as a non-prerelease/Latest only after the remaining gates pass; this decision alone is not publication approval.

The [qualification playbook](docs/release-qualification.md#scoped-v050-kind-only-acceptance) and [package-once procedure](docs/release-artifact-promotion.md#1-build-the-candidate-once) apply this explicit scope. Earlier evidence keeps its original results; record this later scope decision instead of relabeling an unexecuted EKS test.

## Prepare

1. Open a release PR with version changes, changelog entry, release notes, compatibility and migration notes. Verify license ownership, Go dependency/base image attribution, exact engine licenses, distribution permissions, and outstanding security exceptions.
2. Merge after the path-aware CI gate and maintainer review pass. Request extra regression before merge for high-risk changes. Record the exact candidate commit and review public package visibility.
3. Run [Container images and Helm chart](https://github.com/iacstack/iac-stack-controller/actions/workflows/container-images.yml) on main with the release version. It runs the full core validation, both-engine full regression, image builds/smoke and full security gates before publishing. Optionally supply `regression_run_id` for a successful nightly/manual full regression on the exact same main SHA; the workflow checks all 12 jobs and refuses mismatched or incomplete evidence. Leave it empty to run the matrix in the release workflow. Never reuse a published tag; increment the version if defective. Record the publication run ID and source SHA. See [CI and test strategy](docs/ci-validation.md).
4. Run [Documentation consumer acceptance](https://github.com/iacstack/iac-stack-controller/actions/workflows/documentation-acceptance.yml) against the published release and site. Record both engines, skipped authenticated checks, compatibility and EKS status. No production-ready claim without evidence.

## Draft GitHub Release

Run [Draft GitHub release](https://github.com/iacstack/iac-stack-controller/actions/workflows/github-release.yml) on main. Supply the exact version and successful publication run ID. The workflow verifies the publication job and checks public image labels and Helm metadata. It creates a **draft** associated with the publication source SHA, not the later documentation commit. Review the generated draft, changelog, OCI digests, support status, license and acceptance evidence. Publish from GitHub Releases only after these checks; mark alpha/beta/rc as prereleases. Do not mark a prerelease as latest. Review tag and immutable release policy in GitHub settings.

For an older artifact produced before licensing or attribution files existed, a draft can document the historical publication, but does not retroactively license that source or change its images. Do not publicly announce it as a fully licensed distribution. Release a new alpha from the corrected source with fresh checks and proper notices. No automatic public release creation is enabled.

## After release

Check the release page, public OCI pulls, chart version, documentation, known limitations and source revision. Record a support policy and issue links. Investigate failures and publish a new version rather than rewriting a published release.

See [repository setup](docs/repository-setup.md) for administrative settings that are not applied by a source commit.

The opt-in [v0.5.0 one-run package and review path](docs/release-one-run-v050.md) keeps the frozen product source separate from its main-branch CI control plane and requires artifact-specific reviewed evidence before binary distribution. Its fixed Kind correspondence exception is limited to that documented v0.5.0 source pair; the legacy exact-SHA guard is unchanged.

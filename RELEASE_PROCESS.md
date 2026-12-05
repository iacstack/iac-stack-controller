# Release process

This release process draws on the [Tofu Controller release process](https://github.com/flux-iac/tofu-controller/blob/main/RELEASE_PROCESS.md) and [Kubernetes project practices](https://github.com/kubernetes/kubernetes-template-project), adapted to IaC Stack Controller's release artifacts and validation gates.

For new release candidates, use the [manual qualification flow](docs/release-qualification.md) and [package-once promotion guide](docs/release-artifact-promotion.md). The first full release is `v0.1.0`; use the preview and promotion guide for that release and future versions. The legacy rebuild workflow described below remains available for historical prereleases; do not substitute it for promotion after testing a bundle.

## Versioning

Use `vMAJOR.MINOR.PATCH[-alpha.N|-beta.N|-rc.N]` for Git tags, GitHub Releases and images; the chart omits the leading v. Keep the chart's appVersion, documented release selection and example runner tags consistent. The CRD API version is independent. No silent breaking changes; explain alpha API changes explicitly.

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

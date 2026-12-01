# Release process

Inspired by the [Tofu Controller release process](https://github.com/flux-iac/tofu-controller/blob/main/RELEASE_PROCESS.md) and [Kubernetes project practices](https://github.com/kubernetes/kubernetes-template-project). IaC Stack Controller is independent of CNCF; this process is not CNCF certification.

## Versioning

Use `vMAJOR.MINOR.PATCH[-alpha.N|-beta.N|-rc.N]` for Git tags, GitHub Releases and images; the chart omits the leading v. Keep the chart's appVersion, documented release selection and example runner tags consistent. The CRD API version is independent. No silent breaking changes; explain alpha API changes explicitly.

## Prepare

1. Open a release PR with version changes, changelog entry, release notes, compatibility and migration notes. Verify license ownership, Go dependency/base image attribution, exact engine licenses, distribution permissions, and outstanding security exceptions.
2. Merge after relevant unit, API/contract, Helm, E2E, documentation and security checks pass. Record the exact commit; review public package visibility.
3. Run [Container images and Helm chart](https://github.com/iacstack/iac-stack-controller/actions/workflows/container-images.yml) on main with the release version. Never reuse a published tag; if a release is defective, increment its version. Confirm all jobs passed and record the publication run ID and source SHA.
4. Run [Documentation consumer acceptance](https://github.com/iacstack/iac-stack-controller/actions/workflows/documentation-acceptance.yml) against the published release and site. Record both engines, skipped authenticated checks, compatibility and EKS status. No production-ready claim without evidence.

## Draft GitHub Release

Run [Draft GitHub release](https://github.com/iacstack/iac-stack-controller/actions/workflows/github-release.yml) on main. Supply the exact version and successful publication run ID. The workflow verifies the publication job and checks public image labels and Helm metadata. It creates a **draft** associated with the publication source SHA, not the later documentation commit. Review the generated draft, changelog, OCI digests, support status, license and acceptance evidence. Publish from GitHub Releases only after these checks; mark alpha/beta/rc as prereleases. Do not mark a prerelease as latest. Review tag and immutable release policy in GitHub settings.

For an older artifact produced before licensing or attribution files existed, a draft can document the historical publication, but does not retroactively license that source or change its images. Do not publicly announce it as a fully licensed distribution. Release a new alpha from the corrected source with fresh checks and proper notices. No automatic public release creation is enabled.

## After release

Check the release page, public OCI pulls, chart version, documentation, known limitations and source revision. Record a support policy and issue links. Investigate failures and publish a new version rather than rewriting a published release.

See [repository setup](docs/repository-setup.md) for administrative settings that are not applied by a source commit.

# Changelog

Notable changes are recorded here. Releases use Semantic Versioning; prereleases do not guarantee a stable API.

## Unreleased

### Community and distribution
- Add the project's Apache-2.0 license, third-party engine license notices, contributor and security policies, governance, issue and PR templates.
- Define the release process, document comparison and improve published runner attribution.

## v0.1.0-alpha.1 — 2026-12-01

### Added
- Go Kubernetes operator and `iacstack.io/v1alpha1` IaCStack API, dependency coordination, reconciliation, drift scheduling, retries and retain/destroy lifecycle.
- Argo Workflows adapter, execution contract and optional `iacstack` CLI with authorization claim.
- Terraform and OpenTofu runner images, OCI Helm chart and release security gates.
- Documentation, reference workflows and development E2E matrix covering both engines.

### Verification and limitations
- The initial artifact publication completed successfully from commit `f628083ead080e79f1ec6f0630c1e35ff1215d84` ([CI evidence](https://github.com/iacstack/iac-stack-controller/actions/runs/46640503767)).
- Linux/amd64 only; alpha API is experimental. Independent consumer acceptance and real EKS validation remain pending.
- Six narrowly scoped HIGH exceptions in OpenTofu 1.13.11 were accepted by the release gate. This is not a vulnerability-free claim.
- The artifacts predate the repository license and attribution files; see [third-party notices](THIRD_PARTY_NOTICES.md). Do not overwrite the alpha.1 tag with subsequent builds.

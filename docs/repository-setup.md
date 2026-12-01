# Repository administration

The following settings are recommended for the initial independent open-source project. They are not automatically applied by the repository files; an administrator must verify them in GitHub.

## About

- Description: Kubernetes-native IaC lifecycle orchestration. Bring your Terraform and OpenTofu workflows, state and governance.
- Website: https://iacstack.github.io/iac-stack-controller/
- Topics: kubernetes, platform-engineering, infrastructure-as-code, terraform, opentofu, argo-workflows, gitops, kubernetes-operator, golang, helm, cloud-native

Use project-owned branding and accurate badges. Only claim memberships, certifications or endorsements when they have actually been granted and their use is authorized.

## Security and repository settings

- Enable private vulnerability reporting and verify the private reporting form; establish a maintainer contact and independent escalation route as the maintainer group grows.
- Enable Dependabot alerts and secret scanning/push protection where available. Review existing access and secrets; do not copy them into issues or workflow parameters.
- Protect main against force pushes and deletion; require PR review and relevant CI checks as appropriate. For a single-maintainer project, configure review requirements so that the maintainer is not permanently blocked; revisit when another maintainer joins. Require the stable `CI gate` check from `CI / pull request validation` (select the exact observed GitHub check name). Do not require individual conditional checks, nightly jobs or publication jobs on every PR. Remove old required-check names only after the new gate has appeared and passed. The separate Checkov example check is path-filtered; review its result when applicable. See [CI and test strategy](ci-validation.md).
- Protect release tags against accidental mutation; use immutable releases where supported after verifying the release procedure.
- Confirm package visibility for the chart and each runner; packages may have separate permissions from the repository.
- Configure the project logo as organization/repository branding if desired, and verify the public About information and community profile.
- Complete license ownership/redistribution and dependency attribution review before public release announcement.

[Repository settings](https://github.com/iacstack/iac-stack-controller/settings) · [Security settings](https://github.com/iacstack/iac-stack-controller/settings/security_analysis) · [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases)

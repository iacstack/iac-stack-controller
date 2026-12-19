# Product roadmap

The standalone project originates in a Platform Engineering proof of concept. During the initial alpha phase, the project aims to:

- Extract and consolidate the controller, API, and execution contract.
- Establish standalone installation, documentation, and reference workflows.
- Validate brownfield adoption with existing infrastructure and state.
- Validate end-to-end reconciliation, governance, failure recovery, and operational behavior.
- Establish release, contribution, security, and licensing practices.

Additional IaC tools require compatible workflows and separate validation.

## Planned: on-demand and scheduled reconciliation, and Ansible

**Release target:** the next controller release targets on-demand reconciliation and calendar scheduling (EVO-003). Ansible reference validation (EVO-004) remains planned after that release. No version number is assigned here.

- [On-demand reconciliation](planned-evolutions.md#first-increment-request-reconciliation-of-an-existing-stack): request a check of an existing stack through the Kubernetes API, without changing its desired state or bypassing workflow approval.
- [Calendar-based reconciliation](planned-evolutions.md#calendar-based-reconciliation): use Kubernetes-style cron and a separate IANA time zone as an alternative to the existing drift interval. The controller owns both schedules and on-demand requests; Argo only executes the workflow.
- [Ansible reference workflow](planned-evolutions.md#evolution-004--ansible-reference-workflow-validation): provision a VM and verify Nginx on day 1, then maintain a small configuration baseline on day 2 with daily drift checks and an on-demand check. The controller remains independent of cloud, inventory and connection method.

The implemented Kubernetes resource kind is `IaCStack`, with an initial `v1alpha1` API. The current API group is `iacstack.io`. Installation uses the versioned OCI Helm chart and GHCR images. The alpha API does not imply a stable compatibility guarantee.

## Release versioning

The project is pre-1.0. [v0.1.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.1.0) was the first official release after the alpha candidates. See [v0.1.1](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.1.1) for the current release. Future previews use an explicit `alpha.N`, `beta.N` or `rc.N` suffix.

Git tags, GitHub Releases, and the controller, OpenTofu runner, and Terraform runner image tags in GHCR use the same `vMAJOR.MINOR.PATCH` form, with no leading zeros in the numbers. The Helm chart uses the corresponding SemVer without the `v` prefix (for example, `0.1.0-alpha.1`), and `appVersion` will record the Git tag. The Kubernetes API version, such as `v1alpha1`, tracks the resource schema separately.

[Helm chart](../charts/iacstack-controller/) · [Planned evolutions](planned-evolutions.md)

The release procedure and community governance now live in [RELEASE_PROCESS.md](../RELEASE_PROCESS.md) and [GOVERNANCE.md](../GOVERNANCE.md). Distribution review and independent acceptance remain prerequisites for public announcement.

# Product roadmap

The standalone repository is being prepared. The current implementation originates in a Platform Engineering proof of concept. Before an initial public release, the project aims to:

- Extract and consolidate the controller, API, and execution contract.
- Establish standalone installation, documentation, and reference workflows.
- Validate brownfield adoption with existing infrastructure and state.
- Validate end-to-end reconciliation, governance, failure recovery, and operational behavior.
- Establish release, contribution, security, and licensing practices.

Additional IaC tools require compatible workflows and separate validation.

The implemented Kubernetes resource kind is `IaCStack`, with an initial `v1alpha1` API. The final API group is pending domain verification. Installation instructions, compatibility guarantees, and the license will be published once established.

## Release versioning

The project is in unreleased development on the `0.1` line. The first test release is planned as `v0.1.0-alpha.1`, followed by `v0.1.0-alpha.2` if another alpha is needed. Beta and release candidates use `beta.N` and `rc.N`. The first release in this line without a prerelease suffix will be `v0.1.0`.

Git tags, GitHub Releases, and the controller, OpenTofu runner, and Terraform runner image tags in GHCR use the same `vMAJOR.MINOR.PATCH` form, with no leading zeros in the numbers. The Helm chart uses the corresponding SemVer without the `v` prefix (for example, `0.1.0-alpha.1`), and `appVersion` will record the Git tag. The Kubernetes API version, such as `v1alpha1`, tracks the resource schema separately.

[Helm chart](../charts/iacstack-controller/) · [Planned evolutions](planned-evolutions.md)

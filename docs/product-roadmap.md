# Product roadmap

The standalone repository is being prepared. The current implementation originates in a Platform Engineering proof of concept. Before an initial public release, the project aims to:

- Extract and consolidate the controller, API, and execution contract.
- Establish standalone installation, documentation, and reference workflows.
- Validate brownfield adoption with existing infrastructure and state.
- Validate end-to-end reconciliation, governance, failure recovery, and operational behavior.
- Establish release, contribution, security, and licensing practices.

Additional IaC tools require compatible workflows and separate validation.

The implemented Kubernetes resource kind is `IaCStack`, with an initial `v1alpha1` API. The final API group is pending domain verification. Installation instructions, compatibility guarantees, and the license will be published once established.

[Planned evolutions](planned-evolutions.md)

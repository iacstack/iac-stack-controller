# Controller development guide

**Controller v0.9.0.** Use the [independent protected preparations and reviewed publication](docs/delivery-workflows.md#controller-v090-on-github) only after the scoped process decision. Keep preparation separate from human approval of the exact set. Never publish a transport draft or upload this version to public Actions artifacts.

**Other stable Controller releases from v0.8.7.** Follow the [platform release workflow](docs/delivery-workflows.md#hosted-distribution-from-v087). The maintainer dispatch on protected main authorizes direct distribution of that version and platform pair. Keep mandatory license notices, corresponding sources and provenance. Only public distributables may be uploaded. Historical private packaging and G2 instructions do not apply to this workflow.

**Historical operator entry point.** Follow the [Controller delivery cycle](docs/release-cycle.md) for PR routing, source qualification, the private Actions build, artifact acceptance, G2, promotion and documentation. Earlier release-specific commands below describe their original versions.

This repository owns the Kubernetes-native IaC lifecycle coordinator. It does not own the execution engine, infrastructure state, policy evaluation, GitOps, Backstage or MCP. Do not add cross-product changes implicitly.

## Read before design or change
- [Architecture](docs/architecture.md), [implementation architecture](docs/implementation-architecture.md), [execution contract](docs/iacstack-execution-contract.md), [API reference](docs/api-reference.md), [integration examples](docs/workflow-examples.md), and the relevant [design/RFCs](docs/design/).
- Review existing ADRs under `docs/adr/` when present. Read the [decision index](docs/adr/README.md) and relevant successors before changing their contracts.
- [Test documentation](tests/README.md), [CI validation](docs/ci-validation.md), [release qualification](docs/release-qualification.md), [normal release gate](docs/release-normal.md), [licensing](docs/licensing.md).

## Maintainer handoffs
1. Qualification: consider issue or maintainer-submitted problem; do not delete or silently reject proposals. Design: compare relevant contract/RFC/ADR trade-offs and document substantive decisions; obtain explicit scope authorization before implementation.
2. Development: isolate the approved branch; run the relevant smoke tests; add focused contract/API tests with behavior changes. Example: `go test ./...`, `go vet ./...`, `go build -mod=readonly ./cmd ./cmd/iacstack`, `python3 -m unittest discover -s tests/contract`, `helm lint charts/iacstack-controller --strict`. Follow the CI path routing.
3. Qualify: freeze the executable candidate. Run the applicable regression matrix (Kind before EKS). Distinguish workflow engine (Argo/Tekton) from IaC tool (Terraform/OpenTofu). Reuse the EKS session for sequential test/selective retest, then run the ownership-scoped `down` and confirm cleanup. Use actual run/attempt/case evidence, not counts or inferred success. Don't provision AWS without approved scope. Do not build a new candidate just for a harness/docs-only edit unless source equivalence cannot be shown.
4. Documentation: review English and PT-BR guidance, installation, API/CLI, examples, upgrade/rollback and known support limits against the exact accepted artifact; no unsupported claim. Update relevant ADRs with new superseding decisions, do not rewrite history.
5. Release: [package once privately, accept exact artifacts, review G2, promote](docs/release-normal.md). Separate G1 scope approval and G2 publication approval. Never bypass source/third-party/security/notice review or upload an unapproved binary to public Actions. Preserve failed evidence; retry transport without rebuilding approved artifacts.

Report changes, results, exact candidate/runner/qualification evidence, cleanup and residual risks. Keep private process and evidence outside public repositories; never commit credentials, raw sensitive logs or data.

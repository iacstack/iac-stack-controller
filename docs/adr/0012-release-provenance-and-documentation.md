# ADR 0012 — Qualify immutable artifacts and keep the documentation Kubernetes-first

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [RELEASE_PROCESS.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/RELEASE_PROCESS.md); [docs/release-qualification.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/release-qualification.md); [docs/release-artifact-promotion.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/release-artifact-promotion.md); [docs/documentation-acceptance.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/documentation-acceptance.md)
- Related RFC/design: See official references.
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Rebuilding after qualification makes it unclear whether tested bytes are published. Mixing lab fixtures and provider-specific setup with the core contract misleads users about support and portability. Users need reliable migration and a reproducible source relationship.

## Options considered

- Rebuild independently for publishing and rely on a version string: easy, but does not establish artifact correspondence.
- Treat every example or deployment as supported: simplifies messaging, overstates the verified surface.
- Promote the exact reviewed artifact and document portable concepts separately from environment-specific evidence (chosen).

## Decision

Freeze source and contracts for a candidate, build/package it once and qualify the exact bundle (images, chart, CLI, metadata, source correspondence), preserving digests and evidence. Use the release process to define environment/motor/tool scope, regressions and upgrade/rollback acceptance. Promote the immutable qualified bundle after maintainer review rather than rebuilding; verify published assets and metadata. Preserve release-specific evidence without retroactively rewriting historical records. Maintain Kubernetes-first product guidance, with provider-specific IAM, artifact storage and cluster setup in explicit quickstarts/labs. Docs must reflect the applicable contract and known qualification scope.

## Consequences and guarantees

Validate in-place CRD/Helm upgrade handling and retained identity/binding; application rollback is not automatically infrastructure rollback or CRD downgrade. Scope exceptions belong in release records, not claims of general support. Release records and docs stay separate from durable decision rationale.

## Validation

Compare source SHA/tree and artifact digests from qualification to publication, exercise upgrade/rollback and review docs against the released artifact and scope.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0008 — Support Tekton as an opt-in alternative through adapters](0008-execution-engine-adapters.md)
- [ADR 0011 — Keep Backstage and MCP as independent, authorized contract consumers](0011-consumer-boundaries.md)
- [ADR 0013 — Use Apache-2.0 for current project-owned material and preserve provenance](0013-apache-licensing-and-third-party-obligations.md)

# ADR 0013 — Use Apache-2.0 for current project-owned material and preserve provenance

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [docs/licensing.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/licensing.md); [licensing/apache-transition.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/licensing/apache-transition.md); [RELEASE_PROCESS.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/RELEASE_PROCESS.md)
- Related RFC/design: See official references.
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

An open-source controller needs uncomplicated adoption and redistribution while preserving the license grants and obligations of earlier and upstream components. A single top-level license cannot relicense material the project does not own.

## Options considered

- Maintain copyleft for project-authored new revisions: provides different reciprocal terms but adds restrictions the project chose not to impose.
- Apply a new project license retroactively to all artifacts and dependencies: invalidates historical provenance and ignores third-party obligations.
- Adopt Apache-2.0 prospectively for project-owned material and preserve prior grants/third-party scope (chosen).

## Decision

Use the complete official Apache-2.0 license and applicable NOTICE for current authored source and documentation. Preserve prior Apache and AGPL grants for historical releases/snapshots; do not rewrite tags, artifacts or historical license files. Preserve applicable third-party licenses, attribution and required source/access conditions according to the actual materials distributed. Maintain exact paired-source delivery and release correspondence as a project provenance policy, without portraying this as an Apache copyleft obligation.

## Consequences and guarantees

Release review remains artifact-specific; upstream binaries, linked modules, frontend and base components are not blanket relicensed. License text, notice and build-input changes require appropriate re-review. Project trademark rights are not granted by Apache-2.0. Do not extrapolate the current permitted distribution scope of bundled upstream tools to unrelated deployments.

## Validation

Inspect LICENSE/NOTICE, third-party and artifact inventories, paired source, and fail-closed publication review per the licensing and release procedures.

## Related decisions

- [ADR 0012 — Qualify immutable artifacts and keep the documentation Kubernetes-first](0012-release-provenance-and-documentation.md)

# ADR 0014 — Build once in GitHub Actions and promote reviewed bytes

Accepted 2026-12-24. Extends [ADR 0012](0012-release-provenance-and-documentation.md).

The v0.6.0 release reused a privately built bundle. Its promotion needed encrypted transport to a hosted runner. A release-control PR also selected runtime and image jobs for changes confined to evidence handling.

Use one manually dispatched Controller release workflow for future packages. A restricted release executor builds into approved private storage. The producer job, attempt, source tree, inventory and artifact hashes identify the candidate. Qualify and Document supply scoped evidence. Publish verifies real acceptance, security and distribution receipts and a human G2 before copying corresponding source, images and chart. The same reviewed digests govern retries and consumer checks.

Public staging before review would distribute unapproved bytes. A rebuild at publication could differ from the accepted package. An unconfigured private store blocks the official producer. The maintainer must authorize the storage, access and retention. The [cycle runbook](../release-cycle.md) specifies inputs, recovery, responsibilities and evidence invalidation. Changes to these rules require a recorded maintenance decision.

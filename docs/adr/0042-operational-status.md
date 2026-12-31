# ADR 0042 · Operational status and evidence

Proposed for v0.9.1. Supersedes the presentation and TTY choices in ADR 0033 on adoption. Keeps the existing authorization, evidence retention and delivery decisions.

The controller already owns attempt identity, native delivery and claim validation. Reinterpreting these signals in each integration produced incompatible drift and approval labels. Publish one optional v1 snapshot in Stack status during the existing status write. Use the same projection to classify Composition children. Discard the snapshot before compromising space for evidence.

Read clients validate freshness and use one six-column default for terminals and pipes. The raw support view remains available. CLI actions keep their existing live checks. Summary data cannot authorize writes. A missing view yields Unknown. Stored Kubernetes table columns may lag expiry. See the [contract, breaking display changes, tests and rollback](../operational-status-v0.9.1.md).

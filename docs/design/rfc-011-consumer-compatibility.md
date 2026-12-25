# Rfc 011 Consumer Compatibility

Development design. Availability depends on independently verified runtime and artifact pins.

- [ADR 0022 · consumer-conformance-bundle](../adr/0022-consumer-conformance-bundle.md) · Accepted
- [ADR 0023 · review-and-drift-observation](../adr/0023-review-and-drift-observation.md) · Accepted
- [ADR 0024 · workflow-conformance-and-recipes](../adr/0024-workflow-conformance-and-recipes.md) · Accepted
- [ADR 0025 · external-target-ownership](../adr/0025-external-target-ownership.md) · Accepted
- [ADR 0026 · external-events-and-evidence](../adr/0026-external-events-and-evidence.md) · Accepted
- [ADR 0027 · independent-consumer-rollout](../adr/0027-independent-consumer-rollout.md) · Accepted

The seven resources and wire operations remain unchanged. Snapshot freezes placement and identity. Validate rejects invalid profiles. Create uses the same attempt after an ambiguous response only after reconciliation of its receipt. Get correlates native and functional evidence. Cancel requests termination and requires observation. Human delivery is a separate capability.

Readers must tolerate missing projections. Review state Current requires Bound, current observed generation and matching plan, node, UID, sequence, pending gate and deadline. Expired, Closed or IdentityChanged are Invalid. Stale and Incomplete are Unknown. A missing field cannot prove Absent. No projection grants a claim. Drift Detected and InSync require a Confirmed observation. EvidenceGap interrupts coverage. Compare confirmed observation times, never condition age.

Install CRDs before readers. Freeze version, digest, runner, engine, profile, read/write operations and destination for every active client. Preserve legacy text. Suspend incompatible writes at admission, inspect active attempts, retain readers and roll forward if native inputs exist. Never recreate CRDs as rollback.

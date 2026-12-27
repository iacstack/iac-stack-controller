# ADR 0029 · Explicit native output composition and execution metadata

Accepted for development · 2026-12-26 · Controller/CLI 0.8.5.

## Decision

A producer explicitly declares public output names in spec.outputs. The
controller never invokes Terraform or reads its state. The executor sends a
bounded optional outputValues receipt in execution-result, separate from
RFC-008 outputs fingerprint; NoChanges never modifies the fingerprint.
Successful confirmed base attempts publish the complete selected JSON map
and its provenance in status.outputs and status.outputPublication. Failed or
unavailable collection retains previously published values as stale; removal
from the declaration removes exposure and confirmed destroy clears publication.
Individual RunRequests and read-only checks do not replace base outputs.

A consumer declares inputRefs with stack and output names, as well as a
same-namespace dependsOn. Resolved values retain native JSON types and are
frozen with provenance in the attempt wire identity. Literal and runtime
override collisions are rejected. Source changes do not independently
schedule Apply. Retries preserve the prior snapshot; destroy uses the last
successful effective base snapshot. Only ControllerClaimV1 integrations
support inputRefs; existing legacy workflows without refs remain unchanged.
Re-observe source state before managed claim acceptance and use existing
cancellation semantics if the frozen snapshot is no longer current. Kubernetes
does not provide a multi-object CAS, so this is a fresh re-observation with
immutable execution data, not a transaction spanning independent CRs.

executionData is a separate allowlist of public environment-variable names.
Only an explicit CLI collection reads those variables. Default values are
strings; JSON typing requires a deliberate flag. Missing and empty differ.
Values never enter execution inputs, review, policy, or authorization; they
are correlated to the observed native attempt and surfaced as informational
status. Changing only the allowlist does not schedule Apply; current attempts
retain their declaration and later normal attempts use the new one.

## Limits and visibility

Only public non-sensitive data belongs in these maps: status is visible to
existing readers of the IaCStack object, and values may appear in existing
native result parameters. Do not declare credentials or secrets. Native JSON
values preserve the existing input limits. Selected output and execution data
maps are each bounded at 2 KiB and the combined envelope remains 4 KiB.
Terraform/OpenTofu output collection requires sensitivity false and filters
only declared names. Raw stdin is bounded at 64 KiB; do not log it. A selected
file supplied explicitly must already contain only public values. Optional
collection failure is distinguishable from successful mutation.

This ADR refines ADR-0009 only for opt-in public value transport and does not
change the fingerprint, state ownership, approval, claim, or workflow
responsibility model. No cross-namespace output references or implicit
cascading.

For Tekton NoChanges/Deny, the plan signal remains subject to its existing
2,700-byte limit; the optional receipt must fit or become unavailable.
A consumer with a changed declaration should restore the declaration matching
its last applied snapshot before destroying; no destroy may silently adopt
new target values. A read-only check never publishes or updates value maps.

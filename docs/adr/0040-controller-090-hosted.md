# ADR 0040 — Review a single native Controller 0.9.0 build on GitHub

Proposed for v0.9.0 only. Requires a recorded maintainer decision before use.

[ADR 0014](0014-controller-delivery-cycle.md) protects the producer identity
and the reviewed bytes between separate jobs. Hosted runners have disposable
disks. The direct 0.8.7 path uses Actions artifacts accessible to repository
readers. Those artifacts would distribute binaries before digest review.

Use the **Hosted Controller distribution** workflow on protected main. Keep
the six standard runner labels, native packages, notices, SBOM, provenance
and anonymous verification. For this version, choose a single preparation
across platforms followed by a separate publication dispatch. Keep the
transport in an unpublished GitHub release draft distinct from the version
release. No external store, additional secret or access change is required.

GitHub [limits draft listings to writers](https://docs.github.com/en/rest/releases/releases#list-releases).
A draft is [mutable until publication](https://cli.github.com/manual/gh_release_create).
Writers could read, replace, remove or publish it. Before preparation, review
the effective writers including workflows, the proposed destinations and
this risk. Stop unless all are authorized. Store only distributable files
and sanitized integrity metadata. Keep review evidence elsewhere.
Require an exact match to the approved digest on a fresh read. This detects
changes but cannot recover deleted files. Each native file must be
[under 2 GiB](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

This exception changes transport only. The release owner reviews the
specific source, producer, packet, legal terms and limitations before
authorizing publication. On any mismatch or partial write, stop and
inventory the destinations. Never replace a tag or silently rebuild.
After verification, retire the transport draft only under separate review.
See the [operator steps](../delivery-workflows.md#controller-v090-on-github).

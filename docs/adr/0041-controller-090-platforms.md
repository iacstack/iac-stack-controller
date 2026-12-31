# ADR 0041 — Independent native pairs for Controller 0.9.0

Proposed for v0.9.0 only. Supersedes the single preparation and mandatory
macOS scope of [ADR 0040](0040-controller-090-hosted.md) upon adoption.

A queued macOS host can exhaust the wait for an entire preparation.
Separate dispatches and concurrency groups isolate the three operating
systems. Use one protected attempt and one unpublished transport draft per
producer. Windows and Linux each require amd64 and arm64. Start macOS
last if desired. An unselected macOS run has no role in promotion.

Only Linux carries the immutable source, image and chart inputs. Run
package acceptance against those same files on the standard hosted Linux
executor. Compare the runtime configs of both architectures. Block every
critical and every fixable high finding on all four images. Keep raw
reports off public artifacts, logs and drafts. Only write validated
integrity summaries alongside the native files.

The release owner selects and approves the exact producer IDs, review
hashes and Linux evidence hash from one protected revision. Recheck all
selected origins, bytes and manifests before any public write. Include
only those pairs in the release. No late append, implicit fallback,
rebuild or promotion of the transport drafts. Keep the writer, cost,
recovery and separate cleanup controls from ADR 0040.

[Operator steps](../delivery-workflows.md#controller-v090-on-github)

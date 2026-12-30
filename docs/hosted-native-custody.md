# Proposed hosted native custody

This G3 change implements the custody protocol and exercises it on public
GitHub-hosted Linux AMD64 and ARM64 runners using inert test data. The check
has read-only permissions. It cannot create a release, grant G2, change
branch rules or invoke the private release workflow.

## Sequence

1. On protected main, a trusted coordinator must first verify G1, the frozen
   product and control revisions, previous release, source qualification,
   applicable documentation and all required checks. Bind their hashes to the
   workflow run and attempt. Never import release decisions from a PR.
2. Keep each native output on its own fresh disk. Disable cache and workspace
   export. Generate the chart independently on each CPU, normalize tar and gzip
   timestamps before verification, and compare both copies by digest. Give each
   ZIP one owner. ARM64 retains the Linux ARM64 archive and AMD64 retains the
   other five ZIPs, chart OCI layout and corresponding source. Preserve all
   toolchain notices. Derive the exact Krew and checksum bytes from the six
   verified archive hashes using the standard CLI packager. Each producer retains the four
   original native layouts, installed inventories, acceptance and scan files.
3. Run the ordinary artifact, licensing, upstream, security, cleanup and
   documented install, rollback and CLI checks. The custody module consumes
   their results. It cannot replace these checks. Require every report by
   digest. Inspect both provenance and SBOM and the actual default chart image.
4. Upload only the bounded allowlisted receipt as receipt.json. Its immutable
   name includes run, attempt and CPU. Each producer reads the peer receipt
   through the Actions API while its own disk remains live. Both compute the
   same canonical OCI indexes from verified descriptors. No layers, binaries,
   archives, raw scanner output, logs or private paths cross that boundary.
5. The full review packet must include both receipts, the ordinary reviewed
   manifest and bundle index, legal inputs and the distribution decision.
   Each producer waits at most 90 minutes for the exact protected G2 record.
   Check the record again after measuring the local files. A missing peer,
   changed attempt, incomplete evidence, stale decision, changed bytes or
   timeout ends the attempt. Never reuse approval for another run.
6. Both checks must pass before export. Transfer corresponding source first,
   test anonymous retrieval, then transport only the approved binaries.
   Revalidate the ordinary complete bundle, indexes and CLI checksums after
   transport. Preserve the anonymous consumer and Latest checks.

## Review boundary

The PR workflow tests steps 2–4 with synthetic files and exercises step 5
locally with test decisions. Its dispatch surface is limited to pull requests.
The workflow never accepts a production decision. Activation requires review of
the trusted coordinator, the binding of the complete release packet to the
two disk inventories, and the source-first promotion path. The existing
Controller release workflow stays unchanged. If the live producer or retention
window is lost, the bytes are lost. A new build needs a new packet.

## Hosted coordinator amendment

The separate [distribution proposal](delivery-workflows.md#hosted-distribution-review-for-v087)
keeps both Linux workers and adds four ephemeral native CLI workers.
In that workflow each of the six systems owns only its own ZIP and tests
the exact plugin locally. All six remeasure before transfer. The fixture
workflow above remains an isolated two-disk test. The public dispatch
requires the existing deployment policy for controller-release, with a
single branch rule for protected main. A missing environment blocks selection.

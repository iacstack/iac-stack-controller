# Licensing scope and distribution

## Current project choice

Project-authored source and documentation in this revision use **Apache License 2.0**, SPDX **Apache-2.0**. [LICENSE](../LICENSE) is the complete, unmodified official text; [NOTICE](../NOTICE) identifies the project and scope. No new exception, restriction or license condition is added.

This choice is prospective. Earlier Apache-2.0 and AGPL-3.0-only grants are not revoked; tags, releases, binaries and qualified snapshots are not rewritten. The preceding AGPL notice/text remain in LICENSES/ for historical reference. Marked upstream works keep their original terms.

The qualified Policy Gate example ZIP remains the historical Apache-2.0 source snapshot `a1c108f6ce233fc734401c89fc4486c17d7a1dde`, SHA-256 `15569753e9d7fb274204a798a8d1853d05f33b0fc38a817ac59da3ff33606e9b`. That does not grant rights to its separately downloaded historical Gate binary. The three official product image targets do not contain that executable; opt-in examples and private test-tool extensions have separate distribution scopes.

## Ownership and upstream scope

David confirmed authority over the project-owned material imported from the POC. That attestation is retained; it does not cover upstream works. New contributors/imports, marked adaptations and artifact-specific attribution still require review. The bounded technical audit is not a complete legal determination.

[Linked Go evidence](../licensing/go-modules.json) records 82 actual linked modules and root/nested legal-file hashes. Its `NOASSERTION` fields are not blanket approvals. [Frontend metadata](../licensing/frontend-components.json) records locked build inputs, which differ from the assets actually served. Engines, OS/base packages, fonts and upstream files retain their own terms; see [third-party notices](../THIRD_PARTY_NOTICES.md).

## What Apache requires and what the project retains

Apache-2.0 section 4 governs redistribution: retain the applicable license and notices, identify modified files where required, and preserve attribution. Apache-2.0 does **not** require publishing the project's own source when distributing a binary, operating a service, or modifying the tool privately. It does not license project trademarks or remove third-party obligations.

The existing paired-source pipeline is retained as a project release/provenance policy. Its archive records the exact revision/version/toolchain and supplies project source, scripts, vendored linked Go source and complete module ZIPs with nested notices. That is useful evidence and delivery infrastructure; it is not an Apache-specific copyleft requirement. For v0.5.0, the package also includes the indexed original engine/module and Debian source sets used by the three official images; see [upstream source delivery](../licensing/upstream-source-delivery.md). This is artifact-specific, not a claim to include every general-purpose toolchain.

`scripts/collect-licenses.sh LEGAL_DIR MAIN_PACKAGE...` preserves own and linked-module legal files. `scripts/package-corresponding-source.sh OUTPUT_DIR [VERSION]` retains its stable entry point and clean-input guard. It packages a committed snapshot with build metadata, `_corresponding-source-legal/`, vendor and complete module archives. The underscore avoids treating legal copies of upstream Go test files as project packages. Validate extracted archives before claiming they build. Historical archives keep their own identity and results.

For components whose own terms require source access, establish the applicable source form, notices, delivery and retention for that component. A project SPDX identifier, SBOM, generic link or successful transport does not resolve upstream requirements. The [engine distribution record](../licensing/engine-distribution.md) distinguishes the project source archive from private engine/base collections.

## Review before publication

`scripts/check-license.py` checks the official Apache text, scope, inventory freshness and preserved upstream/history files. `--release` remains fail-closed while `licensing/release-review.json` is blocked or unresolved. Human review must bind the current tracked source/legal/build inputs using `--review-input-digest` and `reviewedInputsSHA256`; later changes invalidate that review.

The original source snapshot retains two engineering review items concerning exact artifact inventories/notices and applicable upstream source/access conditions. The published [v0.5.0 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.5.0) resolves them for its immutable bundle through the [artifact-specific main review](../licensing/artifact-reviews/v0.5.0-51421682820.json), actual checks and anonymous source read; the original record is not rewritten. Source-only authorization never approves non-source publication. Other candidates still require their own valid review. The recorded own-material rights and current Apache authorization do not need another same-facts confirmation. Paired-source transport remains normal release/provenance policy, not an unresolved Apache own-source publication question. Historical Gate permission is an opt-in example/download question, not a claim that Gate is embedded in the official Controller/runner images. No approved state is fabricated by this license change; normal CI/security and protected publication gates remain.

See the [transition matrix and rationale](../licensing/apache-transition.md), [official Apache text](https://www.apache.org/licenses/LICENSE-2.0.txt), [Apache licensing FAQ](https://www.apache.org/foundation/license-faq.html) and [SPDX Apache-2.0](https://spdx.org/licenses/Apache-2.0.html). These notes describe technical scope, not legal advice or a compatibility guarantee for every deployment.

The current Terraform intended-use record is limited to David's declared free self-hosted distribution with no linked paid service/support; the pinned terms and scope are recorded in licensing/release-review.json. It is not blanket permission for future paid or hosted offerings.

## Controller v0.9.0 runner review

Read the [exact Terraform 1.17.3 terms](https://github.com/hashicorp/terraform/blob/v1.17.3/LICENSE)
and [official licensing FAQ](https://www.hashicorp.com/en/license-faq).
The BUSL-1.1 terms permit copying and redistribution subject to their conditions.
The Additional Use Grant excludes competitive hosted or embedded offerings.
It specifically excludes unpaid products from the definition of a competitive
offering. Required downloads can count as embedding. Evaluate the complete
offering, including paid support and ties to paid services. A free, self-hosted
distribution with no linked paid service or paid support appears consistent
with the grant on those facts. Reassess before any change to these facts.

The reference Terraform runner checks the archive at runtime and preserves
its ancillary files under `notices/`. The Dockerfile also carries the terms at
`/usr/share/licenses/iacstack/LICENSES/terraform-1.17.3.txt`. The paired source
contains upstream code. Display the exact license conspicuously with each
copy, preserve copyright and notices, and identify modifications. Verify the
actual archive, runner, runtime payload and paired sources for each platform.
Review the independent terms of bundled dependencies and other engines.

The runners use an identified downstream build of kubectl v1.36.8 with
updated dependencies and Go 1.26.12. Compare its own per-architecture
hashes and license inventory. Upstream binary hashes describe the original
release. See the [kubectl inventory](../licensing/native/README.md) for the Kubernetes,
Go and dependency texts supplied in all three reference runners. Distribution
requires a separate rights decision on the exact [private packet](delivery-workflows.md#controller-v090-on-github).

# Licensing scope and future distribution

## Project choice

IaC Stack Controller's own source and documentation in this revision are offered under **GNU Affero General Public License version 3 only**, SPDX **AGPL-3.0-only**. [LICENSE](../LICENSE) is the complete, unmodified FSF text; [NOTICE](../NOTICE) states the project's version-only choice. No new restriction, exception or license clause is added. Marked upstream material keeps its original terms.

This is a prospective source change. Earlier Apache-2.0 grants are not revoked, and previously published tags, binaries, images, charts and release notes are not rewritten. Review the actual notices in each historical revision rather than inferring its license from today's repository. [Historical paths and refs](../licensing/historical-snapshots.json) record the audit scope.

The previously qualified Policy Gate example ZIP is pinned to source `a1c108f6ce233fc734401c89fc4486c17d7a1dde`, SHA-256 `15569753e9d7fb274204a798a8d1853d05f33b0fc38a817ac59da3ff33606e9b`. It is retained as a historical Apache-2.0 source snapshot, outside a retroactive license claim. Its referenced Gate v1.1.0 binary has separate provenance: the Gate tags audited did not contain a project license. Functional qualification is not a licensing authorization. Future newly licensed example packages need their own identity, legal contents and applicable validation.

## Ownership and technical audit

The maintainer explicitly confirmed authority over the project-owned material imported from the POC. That attestation does not cover upstream works and is not independent proof of every right.

The migration reviews tracked headers/notices, authors/coauthor trailers, source imports and upstream adaptations, pinned modules and packaging paths. It is a bounded technical/provenance review, not a complete legal audit or an assurance about an operator's business model. External source, benchmark prose, logos, fonts, base packages and dependencies are not relicensed merely by inclusion. Referenced facts or standards are not a certification.

The [linked module evidence](../licensing/go-modules.json) contains **82 actual linked Go modules**, their versions and root/nested legal-file hashes. `licenseConcluded: NOASSERTION` deliberately does not convert that evidence into an unsupported legal conclusion. [Frontend metadata](../licensing/frontend-components.json) lists locked build inputs separately from actual shipped assets. The [third-party notice](../THIRD_PARTY_NOTICES.md) explains composition and remaining review items.

## Corresponding Source and notices

For future covered binary/OCI distributions, provide the exact Corresponding Source through a license-compliant method. Include the preferred source form, relevant interface/build/install scripts and linked source needed to build or modify the work; retain third-party notices and rights. The standard's exact terms govern; a generic source URL or SBOM alone is insufficient.

`scripts/collect-licenses.sh LEGAL_DIR MAIN_PACKAGE...` preserves own files, Go notices and **nested** legal files from actual linked modules, with module-relative paths. `scripts/package-corresponding-source.sh OUTPUT_DIR [VERSION]` requires Git, Python 3, Go and a clean committed snapshot and packages its source, vendored Go dependencies, legal files and build metadata. The source guard rejects tracked changes, normal untracked files and ignored files inside build/source input roots; generated output such as `dist/` and installed `website/node_modules/` may remain outside those roots. The version is recorded in `SOURCE_VERSION` (default `dev`); binary packaging passes its exact version. Use the recorded revision/toolchain and documented main packages with `go build -mod=vendor`; the recorded build commands disable automatic VCS stamping so an extracted tree cannot inherit an unrelated parent repository identity. Independently validate the extracted archive before making a source-availability claim. Unmodified general-purpose build tools and system libraries are treated according to the license, not relabeled.

The source archive places legal-file copies under _corresponding-source-legal/, retaining their module-relative names and bytes. The underscore keeps notice files such as upstream license_test.go outside Go's recursive package discovery; they remain available for inspection and distribution. Preferred module source is still supplied separately by vendor and complete module ZIPs. This layout change requires a new archive/revision identity and does not rewrite or requalify older source packages.

The publisher must make the paired source accessible when the corresponding non-source artifact is conveyed, with clear directions next to the download, and maintain that availability as required. Unpublished CI artifacts or a draft release do not automatically establish a suitable public source offer. Preserve upstream terms for separate engines and OS packages as well.

## Modified network versions

AGPL section 13 governs a modified version supporting remote network interaction: the operator must prominently offer its Corresponding Source to those interacting users, at no charge. Document the actual deployed revision/modifications and provide that offer in the relevant user-facing surface. Merely invoking an independent CLI or publishing a label is not a blanket conclusion about a combined service. No runtime enforcement or new product behavior is introduced by this migration.

## Review before release

`scripts/check-license.py` checks the text, scope and preserved files. `--release` refuses publication while `licensing/release-review.json` remains blocked or has unresolved items. Resolve ownership/exclusions, linked and aggregated component conditions, actual base/frontend notice coverage, and public paired-source availability before maintainer approval. Existing security, qualification and publication gates continue; do not bypass them or retrofit old release artifacts.

Questions requiring a concrete maintainer/legal decision include the exact business/use case of a BUSL executable, whether a particular integration is an aggregate or combined work, complete sources/notices for the actual artifact, and any rights not established by provenance evidence. These are not resolved by choosing an SPDX string.

## Primary references

- [Official AGPLv3 text](https://www.gnu.org/licenses/agpl-3.0.html), especially sections 1, 4–6, 13–14.
- [SPDX AGPL-3.0-only](https://spdx.org/licenses/AGPL-3.0-only.html): version 3 only versus or-later.
- [Apache compatibility explanation](https://www.apache.org/licenses/GPL-compatibility.html): preserve upstream terms rather than claiming upstream ownership.
- [Mozilla MPL 2.0 FAQ](https://www.mozilla.org/en-US/MPL/2.0/FAQ/): file-level obligations and relevant combination conditions.
- [HashiCorp licensing FAQ](https://www.hashicorp.com/en/license-faq) and the exact pinned BUSL text when Terraform is aggregated.

Release approval must also record the current output of `python3 scripts/check-license.py --review-input-digest` in `reviewedInputsSHA256`. The digest covers tracked source, legal and build inputs, excluding the review record itself; later changes invalidate approval. This binds a human review to inputs, not a legal judgment by the tool.

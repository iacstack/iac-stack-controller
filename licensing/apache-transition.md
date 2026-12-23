# Apache-2.0 transition: scope and check rationale

## Current decision and historical scope

On 23 December 2026 the maintainer selected **Apache-2.0** for the Controller's current project-authored source and documentation. Root/chart/example LICENSE copies use the unmodified [official Apache text](https://www.apache.org/licenses/LICENSE-2.0.txt), SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`. The [SPDX identifier](https://spdx.org/licenses/Apache-2.0.html) is Apache-2.0. No additional clause is introduced.

The preceding main snapshot is `cd1232e398d904a4ae27151d19b2b1d66060be9e`. Its own AGPL text/notice are preserved verbatim in LICENSES/AGPL-3.0-only.txt and LICENSES/controller-agpl-NOTICE.txt. Earlier Apache and AGPL grants remain applicable to their historical copies. Tags, published artifacts, immutable qualification evidence and the qualified Policy Gate ZIP are not rewritten. Executable example YAML is unchanged; example LICENSE/NOTICE/README metadata follows the current own-material choice without changing its recorded qualification identity.

David's own-material POC rights attestation remains recorded. A bounded Git review from the AGPL adoption `60c7bf610b8388ef613b61b86b37e8a9d7f97e0a` through `cd1232e` found 18 commits attributed to David Ferreira, no coauthor trailers and unchanged go.mod/go.sum. This is metadata/provenance evidence, not proof of every right or a substitute for identifying upstream adaptations. Existing external files, nested notices and license inventories remain excluded from the project's relicensing claim.

## What changed in the checks

| Previous project-specific condition | Apache treatment and reason |
| --- | --- |
| Official AGPL text hash/project identifier | Check the official Apache hash and Apache-2.0 identifier instead. |
| Own modified network version source offer | Remove the AGPL section 13 requirement from current guidance; Apache has no such copyleft condition. |
| Own binary source-publication obligation | Remove it as a licensing condition. Apache redistribution still requires its applicable license/notices and modification notices. |
| Paired source before package promotion | Retain the existing release/provenance policy and tests; describe its policy basis rather than inventing an Apache source requirement. |
| Complete engine/OS source inferred from own license | Do not infer this from Apache. Review each upstream component's actual terms and delivery separately. |
| Release approval | Preserve blocked/unresolved and current-input digest binding; no approval is fabricated by changing the license name. |

No security, source-cleanliness, preserved-file, inventory-freshness, approved-input binding or CI guard is removed. No product behavior, public contract, dependency version, engine version, workflow, CRD or Helm default changes. The Dockerfile changes only the project-license annotation; it does not label all image contents Apache.

## Artifact-specific remaining review

| Artifact | Shipped content / remaining conditions |
| --- | --- |
| Controller image / CLI | Own Go payload; linked Go/runtime legal notices and actual platform contents. No Terraform or historical Gate executable in this target. |
| OpenTofu runner | Own CLI plus separate OpenTofu and Debian components; preserve their notices and applicable upstream source conditions. |
| Terraform runner | Own CLI plus separate BUSL Terraform and Debian components; retain exact terms and review the intended distribution/use. |
| Helm chart | Own chart source and legal files; referenced images retain their own terms. No binary is relicensed by chart metadata. |
| Website | Review actual served Docsy/Bootstrap/jQuery/font assets separately from the locked build-dependency list. |
| Private Day2/e2e extensions | Extra tools require their own inventory if distributed; a private test extension is not an official image target. |
| Historical Policy Gate opt-in download | Separate historical binary permission/provenance question; not an embedded dependency of the three official product image targets. |

The real review record remains **blocked** only for final artifact inventory/notice verification and applicable upstream component source/access and redistribution conditions. The existing own-material attestation/authorization is recorded, not requested again. Paired-source transport is a normal release/provenance policy, not another unresolved Apache own-source publication question. Private component archives and source transport tests establish identities/mechanics, not a public upstream source offer or a blanket permission. Apache does not turn `NOASSERTION` inventories into approvals.

## Declared Terraform distribution model

On 23 December 2026 David confirmed: “Projeto gratuito e self-hosted, sem serviço ou suporte pago vinculado nesta distribuição”. This attestation applies to this free self-hosted v0.5.0 distribution. The exact Terraform license remains unchanged (SHA-256 `dc4cb9f6140970b69110d82e8f25545135965ae50f6761ddfd6cd7cf9452bfa9`); its Additional Use Grant defines paid competitive offerings and states that unpaid products are not competitive. The current intended-use question is recorded on that bounded basis. This does not approve every commercial or hosted model, remove upstream redistribution conditions, or waive review if the offering or engine terms change. Remaining final-artifact conditions stay blocked in the record.

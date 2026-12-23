# Current Apache-2.0 transition matrix

The maintainer selected Apache-2.0 for current project-owned material on 23 December 2026. This is a prospective change from the preceding AGPL source revision. Earlier grants, artifacts and upstream terms remain intact. See [scope](../docs/licensing.md) and [rationale](apache-transition.md).

| Area | Current treatment | Preserved boundary |
| --- | --- | --- |
| Own source/docs/chart | Official unmodified Apache-2.0 text, own SPDX/NOTICE/metadata | No runtime or execution-contract change |
| Earlier own-source grants | Keep prior AGPL text/notice and existing Apache history | No tag, release, qualified ZIP or evidence rewrite |
| Third-party code/notices | Preserve exact licenses, module-relative root/nested notices and inventories | No blanket compatibility or redistribution conclusion |
| Own binary source publication | Not required by Apache-2.0 | No AGPL network-source or MPL file-source condition added |
| Paired-source pipeline | Retained project release/provenance policy | Existing integrity/order/input-binding and protected CI remain |
| Engines/base/frontend | Apply each actual shipped component's terms | Upstream source conditions and Terraform BUSL review remain |
| Historical Gate download/private extensions | Separate opt-in/test artifact scopes | Not represented as embedded in official product images |
| Release review | Remains blocked on actual artifact-specific conditions | No synthetic approval or automatic legal conclusion |

Normal checks: `python3 scripts/check-license.py` and the licensing/release tests. `--release` must still refuse the real blocked record. The unchanged source packager entry point remains available for private provenance preparation; do not interpret its output as complete compliance for all aggregated components.

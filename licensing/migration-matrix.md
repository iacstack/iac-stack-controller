# AGPL-3.0-only migration matrix

This proposal changes current project-owned source/documentation prospectively. It does not rewrite tags or revoke earlier grants. See [scope and review limits](../docs/licensing.md).

| Area | Proposed treatment | Evidence or remaining condition |
| --- | --- | --- |
| Own source and docs | Official FSF text, explicit AGPL-3.0-only project choice | Root LICENSE/NOTICE; README, contributing and localized legal pages |
| Third-party code and notices | Retain original terms and module-relative notices | LICENSES/, THIRD_PARTY_NOTICES.md, linked-module and frontend inventories |
| Historical refs and downloads | Preserve bytes and original grants; no retroactive relabeling | historical-snapshots.json; preserved-file hashes |
| Future Go binaries | Pair legal files with exact committed source, vendor and full upstream module archives | Source revision/version/toolchain, archive checksums, offline rebuild |
| Build inputs | Reject tracked changes and untracked/ignored source inputs | check-source-inputs.py; isolated regression test |
| Future releases | Refuse publication until artifact-specific review is resolved and bound to inputs | release-review.json remains **blocked** |
| Runtime and compatibility | No Go/API/CRD/policy behavior change or new runtime enforcement | Functional source and dependency versions preserved |
| Sites and metadata | Update own license and retain upstream asset scope | Strict bilingual Hugo builds and localized footer/legal links |

## Reproduction

Run normal legal checks and the isolated boundary regression with:

```sh
python3 scripts/check-license.py
python3 tests/licensing/test_source_inputs.py
```

On a clean committed checkout with the pinned Go toolchain and required public module archives cached:

```sh
bash scripts/package-corresponding-source.sh /absolute/fresh/output v0.0.0
```

Inspect SOURCE_REVISION, SOURCE_VERSION, SOURCE_TOOLCHAIN and SOURCE_BUILD_NOTES inside the archive. Extract it into a fresh directory and follow its project-specific build command with GOPROXY=off. The test version v0.0.0 is local packaging evidence, not a release or tag. Binary architecture checks do not imply native arm64 execution.

Technical validation does not resolve ownership of external works, complete base-image/frontend distribution obligations, business-specific BUSL conditions, or the actual public source-delivery method. Those remain explicit release blockers. Neither the project SPDX identifier nor an inventory is a complete legal audit.

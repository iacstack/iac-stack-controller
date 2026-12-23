# Third-party licenses and distribution

The AGPL-3.0-only choice covers IaC Stack Controller's own material in this source revision. It does not relicense dependencies, upstream adaptations, engines, OS packages or historical copies. Preserve their exact notices and terms. The complete AGPL text and project choice are separate from upstream licenses.

| Component / distribution | Treatment |
| --- | --- |
| Linked Go packages | Exact module versions in go.mod/go.sum and licensing/go-modules.json; preserve root AND nested legal files, not only module headers. Generated distribution notices retain module-relative paths. |
| Go runtime/standard library | Preserve the actual toolchain LICENSE/PATENTS; the archive records the toolchain. |
| Hugo Docsy v0.14.3 and frontend assets | Upstream Apache-2.0 theme plus component-specific Bootstrap, jQuery, Font Awesome and npm licenses; source references do not relicense them. See LICENSES/docsy-v0.14.3.txt and the locked website dependencies. |
| Terraform CLI 1.17.2, separate runner executable | BUSL-1.1 with its exact Additional Use Grant, preserved in LICENSES/terraform-1.17.2.txt. It is not AGPL or OSI-open-source. Business/use and redistribution review remains required. |
| OpenTofu CLI 1.13.11, separate runner executable | MPL-2.0, preserved in LICENSES/opentofu-1.13.11.txt; keep notices and corresponding upstream source access. |
| robfig/cron v3.0.1 | MIT, preserved in LICENSES/robfig-cron-v3.0.1.txt. |
| Distroless, Debian and installed packages | Component-specific licenses and source obligations; image SBOM and retained package notices require artifact-specific review. |
| Qualified Policy Gate source ZIP / old engine and Gate binaries | Immutable historical snapshots. Do not call them AGPL merely because this repository now uses AGPL for own source. |

The runner calls separate engine executables; it does not statically link Terraform or OpenTofu into the Go program. This is a technical composition fact, not a legal assurance about aggregation, BUSL competitive-use restrictions or an intended hosted/embedded offering. Do not describe the whole runner image as AGPL. The io.iacstack.project-license annotation describes only the project-authored payload; a complete standard OCI license expression requires an artifact-specific component review.

Future binary/OCI/Helm distributions need the appropriate legal files and access to the exact Corresponding Source, including relevant build/install scripts and linked source. The source packager vendors the pinned Go dependency source and preserves nested notices. An SPDX label, SBOM, source URL or LICENSE file alone is not proof of complete compliance.

The licensing migration is under maintainer review. See licensing/release-review.json: release publication is blocked while rights, third-party redistribution, component notice coverage or public Corresponding Source availability is unresolved. The review is technical and bounded, not a complete legal audit.

See [embedded-engine evidence and distribution boundaries](licensing/engine-distribution.md) for the exact inspected payloads, nested notices, source collection method and the limits of the project-only source archive.

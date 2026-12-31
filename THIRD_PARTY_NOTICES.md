# Third-party licenses and distribution

The Apache-2.0 choice covers IaC Stack Controller's own material in this source revision. It does not relicense dependencies, upstream adaptations, engines, OS packages or historical copies. Preserve their exact notices and terms.

| Component / distribution | Treatment |
| --- | --- |
| Linked Go packages | Exact versions in go.mod/go.sum and licensing/go-modules.json; preserve root AND nested legal files and module-relative notices. The inventory is evidence, not a blanket license conclusion. |
| Go runtime/standard library | Preserve the actual toolchain LICENSE/PATENTS. |
| Hugo Docsy and frontend assets | Upstream theme and component-specific Bootstrap, jQuery, Font Awesome/fonts and npm terms; review assets actually served. |
| kubectl v1.36.8+iacstack.1, rebuilt from Kubernetes with Go 1.26.12 and updated Go modules for all three runners | Kubernetes Apache-2.0, Go and bundled dependency terms and attributions in /usr/share/licenses/iacstack/kubectl-NOTICES.txt. See licensing/native/kubectl.json in the paired source. |
| Terraform CLI 1.17.3, separate runner executable fetched and verified by the reference runtime | BUSL-1.1 with its exact Additional Use Grant, preserved in LICENSES/terraform-1.17.3.txt. Business/use and redistribution review remains specific to this executable. It is not relicensed Apache or OSI-open-source. |
| OpenTofu CLI 1.13.13, separate runner executable | MPL-2.0, preserved in LICENSES/opentofu-1.13.13.txt; retain notices and satisfy its source-availability terms. |
| Ansible Runner 2.4.3 and ansible-core 2.21.7 | Apache-2.0 and GPL-3.0-or-later respectively. Preserve installed Python distribution metadata, licenses, and corresponding sources. Review Python and transitive dependencies separately. |
| robfig/cron v3.0.1 | MIT, preserved in LICENSES/robfig-cron-v3.0.1.txt. |
| Distroless, Debian and installed packages | Preserve component-specific notices and satisfy applicable source/distribution obligations for the actual platform and package versions. |
| Qualified Policy Gate ZIP / historical Gate executable | Immutable historical source snapshot and separately licensed executable. These are not included in the four official product image targets. A future opt-in download or redistribution needs its own permission review. |

The runner invokes separate engine executables; it does not statically link Terraform or OpenTofu into the Controller's Go program. This composition fact does not decide business-specific BUSL conditions or the terms of a combined offering. Do not label the entire runner image Apache-2.0. The io.iacstack.project-license annotation describes only the project-authored payload.

Apache-2.0 does not require publishing the project's own source with its binaries. It does require its applicable license/notice and modification notices to be preserved. Dependencies and separate executables can have their own source requirements; changing the project license does not remove those requirements.

The retained paired-source release pipeline is a provenance and delivery policy, not an Apache copyleft obligation. Its project archive and private engine/OS component collections have separate scopes. They do not automatically establish complete upstream compliance or public availability.

See licensing/release-review.json, docs/licensing.md and licensing/engine-distribution.md for the remaining artifact-specific review. Earlier Apache-2.0 and AGPL-3.0-only grants and their notices remain intact for historical copies. No complete legal audit or release approval is asserted.

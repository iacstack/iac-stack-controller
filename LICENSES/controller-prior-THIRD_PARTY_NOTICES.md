# Third-party licenses and distribution

The Apache-2.0 license applies to IaC Stack Controller's own contributions, including the controller, execution CLI, chart and project-authored examples. It does not relicense bundled executables, operating system packages or dependencies. Third-party rights and notices must be preserved.

| Distribution | Third-party component | License / source |
| --- | --- | --- |
| Terraform runner | Terraform CLI 1.17.2 | [BUSL-1.1 license for this version](LICENSES/terraform-1.17.2.txt); [corresponding upstream source](https://github.com/hashicorp/terraform/tree/v1.17.2) |
| OpenTofu runner | OpenTofu CLI 1.13.11 | [MPL-2.0 license for this version](LICENSES/opentofu-1.13.11.txt); [corresponding upstream source](https://github.com/opentofu/opentofu/tree/v1.13.11) |
| Controller and runners | Go dependencies | See go.mod, go.sum, upstream licenses and image SBOM |
| Controller | robfig/cron v3.0.1 | [MIT license](LICENSES/robfig-cron-v3.0.1.txt); [upstream source](https://github.com/robfig/cron/tree/v3.0.1) |
| Controller | Distroless base | [Upstream project and notices](https://github.com/GoogleContainerTools/distroless) |
| Runners | Debian base and installed packages | Package-specific licenses, retained in the image where supplied |

The Terraform runner contains source-available Terraform, not an entirely Apache-licensed or OSI-open-source image. The upstream Business Source License imposes conditions on redistribution and competitive hosted or embedded use; see the exact version license and [HashiCorp licensing FAQ](https://www.hashicorp.com/en/license-faq). Confirm that the intended distribution and use are permitted. No legal assurance is made by this notice. Users can instead supply their own compatible runner and engine under their own licensing arrangements.

The OpenTofu executable remains MPL-2.0; the corresponding unmodified source is available from its upstream release. Preserve upstream notices and source availability for binary redistribution. OCI SBOM/provenance are evidence of composition, not a complete license audit.

Before every release, verify the actual pinned engine versions, corresponding license texts, dependencies and base-image notices. This file identifies key components; it is not an exhaustive third-party attribution inventory. Complete the redistribution review before publicly announcing a release.

Historical note: alpha.1 images and chart were published from commit `f628083ead080e79f1ec6f0630c1e35ff1215d84` before these repository notices existed. Do not overwrite that tag or claim the historical image contains these notices. A new version must be built after the notices and distribution review are complete.

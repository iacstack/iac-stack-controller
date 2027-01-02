---
title: Release security
description: Understand the build and scope of the controller security checks.
weight: 18
---

[{{% current-release %}}](https://github.com/iacstack/iac-stack-controller/releases/tag/{{% current-release %}}) · [Controller release](https://github.com/iacstack/iac-stack-controller/blob/daa025414ec68fb51ab88b837c9263c28aa75b81/.github/workflows/release.yml)

## Historical process · 0.8.5

Version 0.8.5 uses the manual [Publish Controller 0.8.5](https://github.com/iacstack/iac-stack-controller/actions/workflows/release-085.yml) workflow. Packaging checks the product inputs, corresponding source, notices, provenance, component inventory and controller scan.

The packaged CLI generates workflows and checks contracts offline for all six profiles. Kind exercises the NGINX example and a rollback to the previous controller with legacy stacks. After manual review of the exact package, the publication job verifies hashes, publishes corresponding source and checks anonymous access before marking the release Latest. Offline checks do not run EKS workloads.

Images target Linux/amd64. The six plugin ZIPs cover Linux, macOS and Windows on amd64 and arm64. Cross-compilation alone cannot establish native operation on each target. A [local Krew manifest]({{< relref "/docs/getting-started/krew" >}}) does not imply public index publication.

| Check | Release gate |
| --- | --- |
| CodeQL (Go) | Reject findings with security severity of 7 or higher. |
| govulncheck | Scan reachable vulnerabilities in the project's Go code and dependencies; a failing scan blocks publication. |
| Trivy | Scans the controller image only. Rejects CRITICAL findings and HIGH findings with a known fix. |

**Runners:** the Terraform and OpenTofu reference images still have builds, smoke tests and composition metadata, but this pipeline does not run vulnerability scans on them. A passing gate is not a security attestation for either runner. Review upstream advisories and assess the image for your environment before distributing or adopting it.

HIGH findings without a known fix and lower-severity findings remain in the reports. A green gate does not mean the controller image is vulnerability-free.

Security reports are uploaded as GitHub Actions artifacts. See the [Security checks workflow](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml).

Use a matching chart and runner version, keep the registry and workflow identities scoped to their purpose, and review your infrastructure policies independently. The product's release security checks do not replace the governance of the IaC workflows that users register.

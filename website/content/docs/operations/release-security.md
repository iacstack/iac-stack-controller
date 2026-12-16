---
title: Release security
description: Understand the build, vulnerability gates and upstream exceptions for release images.
weight: 18
---

Pull requests touching Go code run code security checks; changes to image inputs also run the image security gates. Full scans run nightly, on demand and before release. The release workflow builds and smoke-tests the controller, Terraform runner and OpenTofu runner, and runs the security workflow before publishing the images and Helm chart to GHCR. Release images currently target Linux/amd64 and include SBOM and build provenance attestations.

| Check | Release gate |
| --- | --- |
| CodeQL (Go) | Reject findings with security severity of 7 or higher. |
| govulncheck | Scan reachable vulnerabilities in the project's Go code and dependencies; a failing scan blocks publication. |
| Trivy | Scan all three image targets. Reject CRITICAL findings and HIGH findings with a known fixed version, except explicitly accepted upstream findings. |

HIGH findings without a known fix and lower-severity findings remain in the reports. A green gate does not mean the images are vulnerability-free.

The initial release gate records narrowly scoped HIGH-severity exceptions in the official OpenTofu 1.13.11 binary. The exceptions match the engine version, binary path, CVE, package and installed version. They do not apply to the controller or Terraform runner and do not suppress CRITICAL findings. Review these exceptions when updating OpenTofu.

**Temporary exception:** `CVE-2026-116591` affects `github.com/klauspost/compress` v1.19.2, bundled in the official OpenTofu 1.13.11 binary. The dependency fix is in v1.20.2 and must still reach the upstream binary. The finding remains in the Trivy report and gate summary. The exception expires at 00:00 UTC on January 16, 2027 or on an OpenTofu version change, whichever is first. Remove it when adopting the patched upstream binary.

The reports are uploaded to GitHub Actions as artifacts. Inspect the [Security checks workflow](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml) and the [release gate policy](https://github.com/iacstack/iac-stack-controller/blob/main/.github/security/trivy-release-gate.jq) for the current implementation.

Use a matching chart and runner version, keep the registry and workflow identities scoped to their purpose, and review your infrastructure policies independently. The product's release security checks do not replace the governance of the IaC workflows that users register.

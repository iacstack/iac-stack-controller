---
title: Release security
description: Understand the build and scope of the controller security checks.
weight: 18
---

Pull requests touching Go code run code security checks; changes to build inputs also run the controller image gate. Full scans run nightly, on demand and before release. The release workflow builds and smoke-tests the controller, Terraform runner and OpenTofu runner, and runs the security workflow before publishing the images and Helm chart to GHCR. Release images currently target Linux/amd64 and include SBOM and build provenance attestations.

| Check | Release gate |
| --- | --- |
| CodeQL (Go) | Reject findings with security severity of 7 or higher. |
| govulncheck | Scan reachable vulnerabilities in the project's Go code and dependencies; a failing scan blocks publication. |
| Trivy | Scans the controller image only. Rejects CRITICAL findings and HIGH findings with a known fix. |

**Runners:** the Terraform and OpenTofu reference images still have builds, smoke tests and composition metadata, but this pipeline does not run vulnerability scans on them. A passing gate is not a security attestation for either runner. Review upstream advisories and assess the image for your environment before distributing or adopting it.

HIGH findings without a known fix and lower-severity findings remain in the reports. A green gate does not mean the controller image is vulnerability-free.

Security reports are uploaded as GitHub Actions artifacts. See the [Security checks workflow](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml).

Use a matching chart and runner version, keep the registry and workflow identities scoped to their purpose, and review your infrastructure policies independently. The product's release security checks do not replace the governance of the IaC workflows that users register.

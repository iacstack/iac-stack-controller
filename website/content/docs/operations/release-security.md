---
title: Release security
description: Understand the build and scope of the controller security checks.
weight: 18
---

The v0.7 candidate uses `release.yml` on GitHub Actions. Source qualification and artifact acceptance are separate stages. After source verification the official build creates one package on an approved private runner and volume. Installation, upgrade and compatible rollback tests must exercise those exact bytes.

Review the image and chart digests, provenance, SBOM, licenses, notices, security findings and CLI checksums. Human distribution approval binds the exact digests. Promotion reuses that package. On failure retain evidence and resume the affected stage. Candidate distribution and public consumer checks are pending.

Images target Linux/amd64. The six planned plugin ZIPs cover Linux, macOS and Windows on amd64 and arm64. Cross-compilation alone cannot establish native operation on each target. A [local Krew manifest]({{< relref "/docs/getting-started/krew" >}}) does not imply public index publication.

| Check | Release gate |
| --- | --- |
| CodeQL (Go) | Reject findings with security severity of 7 or higher. |
| govulncheck | Scan reachable vulnerabilities in the project's Go code and dependencies; a failing scan blocks publication. |
| Trivy | Scans the controller image only. Rejects CRITICAL findings and HIGH findings with a known fix. |

**Runners:** the Terraform and OpenTofu reference images still have builds, smoke tests and composition metadata, but this pipeline does not run vulnerability scans on them. A passing gate is not a security attestation for either runner. Review upstream advisories and assess the image for your environment before distributing or adopting it.

HIGH findings without a known fix and lower-severity findings remain in the reports. A green gate does not mean the controller image is vulnerability-free.

Security reports are uploaded as GitHub Actions artifacts. See the [Security checks workflow](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml).

Use a matching chart and runner version, keep the registry and workflow identities scoped to their purpose, and review your infrastructure policies independently. The product's release security checks do not replace the governance of the IaC workflows that users register.

# Security policy

## Supported versions

The project is in early alpha. Only the latest published alpha is the intended target for security fixes, on a best-effort basis; no production support or remediation SLA is promised. Older releases may receive no backports. See [releases](https://github.com/iacstack/iac-stack-controller/releases) for current status.

## Report a vulnerability privately

Use [GitHub private vulnerability reporting](https://github.com/iacstack/iac-stack-controller/security/advisories/new) when enabled. Do not post exploit details, credentials, state or plans in public issues. If the private form is unavailable, contact a listed [maintainer](MAINTAINERS.md) privately using a contact method they have made available; if no channel is available, request a private reporting channel without revealing the vulnerability. Repository administrators must enable and verify private vulnerability reporting before public announcement.

Include affected release and component, reproducible steps in a disposable environment, impact and suggested mitigation if available. The maintainer will triage, coordinate disclosure and publish an advisory when appropriate. Do not assume a guaranteed response time; this is a volunteer alpha project.

## Release security

The release gates use govulncheck, CodeQL and Trivy. CRITICAL image findings block release; HIGH with an available fix block unless a narrowly documented exception applies. Known exceptions and reports are described in [release security](https://iacstack.github.io/iac-stack-controller/docs/operations/release-security/). Gates are not an independent audit or a claim that vulnerabilities are absent. Responsible use requires trusted workflows, scoped identities, protected state and plan artifacts, and backend locking.

See [CI and test strategy](docs/ci-validation.md) for code-only PR security checks, full image scans on relevant changes, nightly scans and mandatory release gates.

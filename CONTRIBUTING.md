# Contributing to IaC Stack Controller

Welcome! We value focused, reproducible contributions from infrastructure and platform engineers. Read the [Code of Conduct](CODE_OF_CONDUCT.md), [governance](GOVERNANCE.md), and [architecture](docs/architecture.md). English is preferred for shared technical discussion; Portuguese contributions are welcome.

## First contribution

1. Search existing issues; open a bug or proposal with the relevant context. Use a small PR for documentation corrections.
2. Fork the repository, branch from main and make a focused change. Discuss substantial CRD, execution contract or safety changes before implementation.
3. Add regression coverage and update affected documentation (including EN/PT where applicable).
4. Run the checks relevant to your changes below. Open a PR describing the change, risk, test evidence and compatibility impact.
5. A maintainer reviews and merges after the path-aware **CI gate** and review are satisfactory. The full regression matrix is not a mandatory check on every PR. Never include secrets, corporate code, proprietary material or sensitive plan/state data.

```bash
go test -race ./...
go vet ./...
python3 -m pip install PyYAML jsonschema
python3 -m unittest discover -s tests/contract
helm lint charts/iacstack-controller --strict
```

See [CI and test strategy](docs/ci-validation.md) for change-based routing, full regression and release validation. Documentation-only contributions do not need Go, Kind or image builds unless their changes affect executable examples or build configuration. Maintainers may request a targeted or full regression for risky changes before merging.

See [tests](tests/README.md), [development setup](docs/development-quickstart.md), and [release process](RELEASE_PROCESS.md). E2E uses a disposable Kind cluster; public artifact acceptance is separate. Use gofmt for Go. Keep lifecycle orchestration separate from IaC-specific logic; preserve backward compatibility where possible, and explicitly describe any alpha API break.

## Contributions and licensing

Submit only material you have the right to license under [Apache-2.0](LICENSE). Intentional new contributions must be offered under that license; preserved third-party material keeps its upstream terms. This change does not revoke earlier Apache-2.0 or AGPL-3.0-only grants. We encourage DCO sign-off (`git commit -s`) as a lightweight provenance practice; no CLA or automated DCO gate is in place at this stage. Do not add third-party dependencies or binaries without reviewing their licenses and attribution requirements.

Security reports belong in the private reporting channel described in [SECURITY.md](SECURITY.md), not public issues. For changes affecting claim/authorization, identity, backend, or deletion, explicitly describe failure and no-mutation scenarios.

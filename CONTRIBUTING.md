# Contributing to IaC Stack Controller

Welcome! We value focused, reproducible contributions from infrastructure and platform engineers. Read the [Code of Conduct](CODE_OF_CONDUCT.md), [governance](GOVERNANCE.md), and [architecture](docs/architecture.md). English is preferred for shared technical discussion; Portuguese contributions are welcome.

## First contribution

1. Search existing issues; open a bug or proposal with the relevant context. Use a small PR for documentation corrections.
2. Fork the repository, branch from main and make a focused change. Discuss substantial CRD, execution contract or safety changes before implementation.
3. Add regression coverage and update affected documentation (including EN/PT where applicable).
4. Run the checks below. Open a PR describing the change, risk, test evidence and compatibility impact.
5. A maintainer reviews and merges once required CI and review are satisfactory. Never include secrets, corporate code, proprietary material or sensitive plan/state data.

```bash
go test -race ./...
go vet ./...
python3 -m pip install PyYAML jsonschema
python3 -m unittest discover -s tests/contract
helm lint charts/iacstack-controller --strict
```

See [tests](tests/README.md), [development setup](docs/development-quickstart.md), and [release process](RELEASE_PROCESS.md). E2E uses a disposable Kind cluster; public artifact acceptance is separate. Use gofmt for Go. Keep lifecycle orchestration separate from IaC-specific logic; preserve backward compatibility where possible, and explicitly describe any alpha API break.

## Contributions and licensing

Submit only material you have the right to license under [Apache-2.0](LICENSE). By submitting an intentional contribution for inclusion, you agree to the contribution terms in section 5 of that license. We encourage DCO sign-off (`git commit -s`) as a lightweight provenance practice; no CLA or automated DCO gate is in place at this stage. Do not add third-party dependencies or binaries without reviewing their licenses and attribution requirements.

Security reports belong in the private reporting channel described in [SECURITY.md](SECURITY.md), not public issues. For changes affecting claim/authorization, identity, backend, or deletion, explicitly describe failure and no-mutation scenarios.

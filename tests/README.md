# Testing

Run from the repository root. See [CI and test strategy](../docs/ci-validation.md) for automatic checks by change, nightly/manual regression and release gates. Contributors need only the relevant checks for their changes; maintainers can request extra regression.

| Layer | Command |
| --- | --- |
| Go unit tests | `go test -race ./...` |
| Go vet | `go vet ./...` |
| API server integration | Run the `envtest` job in CI, or set `KUBEBUILDER_ASSETS` locally and run `go test -race -count=1 ./internal/controller -run TestEnvtest`. |
| Contract and manifests | With PyYAML and jsonschema installed, run `python3 -m unittest discover -s tests/contract`. |
| Kubernetes end to end | Follow the [Kind suite guide](e2e/README.md) for Terraform and OpenTofu. |

| Consumer documentation | [Release acceptance suite](acceptance/README.md) — public packages and published site assets, plus plan-only Checkov/Infracost tests. |

## Release promotion

See the [qualification checklist](../docs/release-qualification.md) and [artifact acceptance and promotion guide](../docs/release-artifact-promotion.md). Run the registry-free checks with `python3 tests/release/test_bundle_promotion.py`.

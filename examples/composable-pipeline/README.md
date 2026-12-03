# Composable pipeline reference (development)

Optional examples, not a controller feature or a prerequisite. See the
[English lab guide](../../website/content/docs/labs/composable/_index.md) or
[guia em português](../../website/content/docs/labs/composable/_index.pt-br.md)
for setup, walkthroughs, and what is safe to publish. To review the development
website without changing GitHub Pages, see
[Preview the next alpha without opening a PR](../../website/README.md#preview-the-next-alpha-without-opening-a-pr).

- `recipes.yaml` orders the shared Argo templates and pins policy profiles in the workflow, never in an IaCStack input.
- `scripts/` has one entry point per stage (`validate.sh`, `plan.sh`, `apply.sh`, `opa.sh`, and `checkov.py`), plus separate approval and routing steps. Shared helpers live in `scripts/helpers/`: `runtime.sh` reads and validates the execution intent, and `auth.sh` handles optional AWS role chaining.
- `policy/` contains Rego modules, its profile catalog, aggregation, and tests.
- `render.py` renders values, templates, immutable ConfigMaps, and one stack per recipe. It does not apply resources.
- `tests/verify.py` checks the rendered recipes and uses a fake AWS CLI to test zero, one, and two STS role hops.

```bash
python tests/verify.py
opa check --strict policy
opa test --fail-on-empty policy
python render.py --out /tmp/iacstack-compose
argo lint --offline --kinds=workflowtemplates /tmp/iacstack-compose/workflows.yaml
```

Only the examples in this directory are changed. The official pipeline, released
images, controller API, and Helm chart are not modified.

## Optional managed approval

On this development branch, render with `--managed-approval` to use the Kubernetes decision flow for Manual Approval and for OPA's RequireApproval route. Argo publishes and serves the review artifact using your configured storage; the controller does not read or store it. See the [terminal guide](../../docs/managed-approval.md) for the contract, prerequisites and commands.

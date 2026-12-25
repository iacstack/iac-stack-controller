# Generate a native workflow

[Português](generate-workflow.pt-BR.md) · [ADR 0028](adr/0028-generate-native-workflows.md) · Development preview, Controller/CLI 0.8

Use `iacstack generate workflow` or `kubectl iacstack generate workflow` in an existing writable directory. Neither entry point contacts Kubernetes, Git or AWS. Default output is a new **terraform-argo-pvc-manual-approval** directory. Existing targets are refused. See `--help` for the exact catalog pins.

```sh
iacstack generate workflow --engine argo --tool terraform --preset manual-approval \
  --backend s3 --region us-east-1 --bucket my-terraform-state --state-prefix iacstack/sandbox \
  --name terraform-manual --service-account iacstack-runner --output ./terraform-manual

kubectl iacstack generate workflow --engine tekton --tool opentofu --preset direct-apply \
  --backend pvc --storage-class standard --name opentofu-direct

iacstack generate workflow --preset policy-gate --name reviewed
```

| Option | Default and scope |
|---|---|
| `--engine`, `--tool` | argo or experimental tekton, terraform 1.17.2 or opentofu 1.13.11. First in each pair is the default. |
| `--preset` | manual-approval by default. direct-apply omits business review. policy-gate delegates routing. |
| `--backend` | pvc with `--storage-class standard` describes existing storage. s3 needs `--region` and `--bucket`, with `--state-prefix iacstack` by default. |
| `--name`, `--output` | TOOL-ENGINE-BACKEND-PRESET, maximum 55 DNS label characters. The directory defaults to this name. |
| `--service-account`, `--runner-image` | iacstack-runner and a pinned local Linux/amd64 reference. Override the image using a reviewed registry/path@sha256 digest. |
| `--scripts-repository`, `--scripts-path`, `--scripts-revision` | Set together. Default [Controller kit](../examples/orchestration/v1/workflow) at `e7b043f9cbbd92a2d88d1b25901447b2cc907b78`. Optional `--scripts-auth-ref`. |
| `--policy-repository`, `--policy-revision`, `--policy-config`, `--policy-profile` | Set together only for policy-gate. Default [Gate pack](https://github.com/iacstack/iac-policy-gate/tree/8f089017af714b4181af9b10e01b05e517fa3ba3) with policy-gate.yaml and basic. Optional `--policy-auth-ref` and `--deploy-policy`. |

## Prepare the destination

1. Install Controller and engine separately. The native profile fixes the stack namespace, execution namespace, engine, existing account and standard parameter mappings. Avoid static alias collisions. Restrict publishers, module versions, Pod execution, volume access, review decisions and claims. Argo uses the selected ServiceAccount and needs artifact storage for manual reviews. Tekton gets its account from the profile. Match the account annotation before registration. Enable the CustomRun gate when reviews are possible and write-once storage for sanitized reviews. Follow [authorized profiles](adr/0020-authorized-execution-profiles.md).
2. The default localhost image is an unpublished development reference. Preload that exact digest or supply a reviewed image. Provide Python 3.11+ with sqlite3, Git HTTPS and CA roots, iacstack with the 0.8 execution contract, kubectl for Tekton, the exact selected tool and Gate v1.2.1 for policy-gate. Use a non-root UID and private writable /tmp. Verify the toolchain and its licenses. Keep old runner digests and Git commits available during recovery.
3. Prepare private POSIX claim NAME-work for sensitive plans, state-derived data and attempt locks. For PVC also provide NAME-state in the selected class. Require compatible scheduling, cross-pod locking, durable writes and restricted permissions. Use RWX when scheduling across nodes. Keep the state claim across attempts. For S3, preconfigure the same-account ServiceAccount identity, existing bucket and restricted prefix including lockfiles. The backend uses encryption and native locking. No account discovery, switch role, IAM or resource creation by the generator. Provider settings belong to the platform and module.
4. The stack namespace and UID determine the state key. Attempts have separate run UID directories. Do not rename a PVC workflow, change backend or recreate a stack to migrate state. Preserve state and investigate any interrupted claim against the target. Never replay a claimed plan. Clean up only owned, expired work and review data after reconciliation. Drain users before removing a definition.

## Customize the three sources

Platform maintainers can copy the v1 kit, preserving the parent governed.py helper, runner.py, policy.py and platform.json. The bootstrap fetches each approved HTTPS source by full lowercase commit and checks detached HEAD. Keep configuration paths relative to the checkout. For private Git, provision a scoped read identity at /etc/iacstack-git/NAME/config through the platform. Pass only the name. A missing revision, reader, file or tool stops the attempt. Verify repository and module admission independently. Replace both illustrative commits below with reviewed commits.

```sh
iacstack generate workflow --preset policy-gate --name team \
  --scripts-repository https://github.com/example/platform-workflows.git \
  --scripts-path scripts/terraform --scripts-revision aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
  --scripts-auth-ref platform-reader \
  --policy-repository https://github.com/example/infrastructure-policies.git \
  --policy-revision bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \
  --policy-config policy-gate.team.yaml --policy-profile ownership --policy-auth-ref policy-reader
```

The module alias, allowed paths and trusted environment come from platform.json. The example uses iacstack-reference and environment **reference**. Preserve the alias or adapt the example for your approved catalog. Use backend-free modules with pinned dependencies and read-only provider locks where needed. The runner supplies backend configuration. Stack inputs are public, typed module data. They cannot change the preset or deployment context.

[Gate walkthrough §3](https://github.com/iacstack/iac-policy-gate/blob/v1.2.1/docs/custom-policy-walkthrough.md#3-define-your-own-deployment-decision) separates checks from release decisions. The runner invokes the published binary on the saved plan's JSON with config and profile plus `--deploy-policy examples/deployment/deploy.rego` from the **same checkout** and a generated `--deploy-context` containing platform environment and validated intent operation. Forks can override the relative decision path. Inspect the original policy before reuse. Its narrow UAT example is unsuitable as a general production authorization.

The runner checks the report status, revision, profile and plan, context and decision digests. Deny blocks. Technical failure stops with no fallback. RequireApproval routes to a one-hour review tied to the saved plan and attempt. Allow continues to technical authorization. A clean apply plan can terminate without a write. Argo emits the request, Tekton supplies marked evidence. Both require an exclusive claim before applying the saved bytes. Verified requires a successful post-apply plan showing convergence. A successful Pod alone provides insufficient evidence.

## Validate and register

```sh
cd reviewed
iacstack contract validate workflow.yaml
iacstack contract test workflow.yaml
```

Review generation.lock.yaml for provenance and file digests. These checks cover static structure and synthetic evidence. Prove runtime and permissions independently. After review, register **only workflow.yaml** using `kubectl apply -n EXECUTION_NAMESPACE -f workflow.yaml` in a verified context or a reviewed GitOps PR with an explicit destination and file selection. A compatible native profile requires no new alias or Helm upgrade. Keep examples/stack.example.yaml outside the sync set. Check workflowRef.name and sourceRef. Register the intention separately in the stack namespace. OnDemand and Retain require an explicit run. Continuous may start on first sync.

For local development, run `go test ./internal/cli/... ./internal/controller ./cmd/iacstack`. With the local tools above, PyYAML and GATE_FIXTURES pointing at the pinned checkout, run `python3 -B -m unittest discover -s examples/orchestration/v1/workflow` and `python3 -B tests/generator/offline_review.py`. The fixture substitutes local sources and stops before any real claim. No native runtime is certified.

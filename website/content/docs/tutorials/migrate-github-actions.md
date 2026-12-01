---
title: Migrate a GitHub Actions pipeline
description: Translate an existing plan/apply pipeline while preserving state.
weight: 85
---

GitHub Actions YAML is not imported directly. Preserve infrastructure, modules, state and reusable scripts; adapt orchestration and identity.

## Before and after

```yaml
# Existing GitHub Actions plan job fragment
jobs:
  plan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
      - run: terraform init -input=false
      - run: terraform validate
      - run: terraform plan -input=false -out=change.plan
```

| Existing mechanism | Argo equivalent |
| --- | --- |
| checkout/ref | Validated intent and immutable revision |
| setup-terraform | Pinned runner or own image with CLI |
| jobs/needs | Steps or DAG |
| upload-artifact | PVC or artifact repository |
| environment approval | Argo suspend/policy and separate controller grant |
| OIDC role | Cluster workload identity |
| job exit | Argo status plus functional result |

```yaml
# Argo template fragment
script:
  image: ghcr.io/iacstack/iacstack-runner-terraform:v0.1.0-alpha.2
  command: [bash]
  env:
    - {name: INTENT, value: "{{workflow.parameters.intent}}"}
    - {name: WORKFLOW, value: "{{workflow.name}}"}
  source: |
    set -euo pipefail
    iacstack intent get sourceRef.repository
    # Resolve validated source and target, run existing plan script.
    # Publish resolved-source and functional result via CLI.
```

These snippets are fragments, not complete runnable workflows. For a concrete complete pipeline, use [Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}}) and its downloadable manifest. Adapt source, backend, input mapping and identity. Preserve the saved plan through [workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}); integrate the CLI using [custom runners]({{< relref "/docs/tutorials/custom-runner" >}}). A plan-only review must not claim Verified for unapplied changes.

## Cutover
Test on isolated state. Record resource IDs, back up state, verify exact backend key, identity and engine/provider versions. Stop previous writers, review first real plan with mutation disabled, investigate unexpected differences. Only then enable governed apply. Rollback requires draining attempts and stopping the new writer before restoring the old one.

[Full adoption checklist]({{< relref "/docs/tutorials/bring-your-own" >}}) · [CLI reference]({{< relref "/docs/reference/execution-cli" >}})

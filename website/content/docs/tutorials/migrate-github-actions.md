---
title: Migrate a GitHub Actions pipeline
description: Translate an existing plan/apply pipeline while preserving state.
weight: 85
---

Preserve infrastructure, modules, state and reusable scripts. Adapt orchestration and identity to the selected engine. This example uses Argo.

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

### Run the script from the repository

Extract the plan commands from the job into `plan.sh`. Check out a trusted automation revision into the workspace and mount that directory at `/opt/automation`. This fragment shows the Argo plan container. Use the reference image or [your own image]({{< relref "/docs/tutorials/custom-runner" >}}).

```yaml
container:
  image: ghcr.io/iacstack/iacstack-runner-terraform:v0.8.5
  command: [bash]
  args: [/opt/automation/plan.sh]
  env:
    - {name: INTENT, value: "{{workflow.parameters.intent}}"}
    - {name: WORKFLOW, value: "{{workflow.name}}"}
    - {name: IACSTACK_WORKFLOW_UID, value: "{{workflow.uid}}"}
  volumeMounts:
    - {name: automation, mountPath: /opt/automation, readOnly: true}
    - {name: workspace, mountPath: /workspace}
```

The `automation` volume contains pipeline logic. `spec.sourceRef` selects the Terraform module. Validate the source, resolve its commit and save the plan in `/workspace`. Apply needs the [same saved plan]({{< relref "/docs/tutorials/workspace-artifacts" >}}), target and authorization. Use `Verified` only after applying the change and checking the outcome.

See [complete Argo and Tekton workflows]({{< relref "/docs/reference/workflows" >}}) with checkout, RBAC and separate scripts.

## Cutover
Test on isolated state. Record resource IDs, back up state, verify exact backend key, identity and engine/provider versions. Stop previous writers, review first real plan with mutation disabled, investigate unexpected differences. Only then enable governed apply. Rollback requires draining attempts and stopping the new writer before restoring the old one.

[Full adoption checklist]({{< relref "/docs/tutorials/bring-your-own" >}}) · [CLI reference]({{< relref "/docs/reference/execution-cli" >}})

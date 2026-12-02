---
title: Workflow tutorials
description: Choose direct apply, manual approval or OPA governance.
weight: 40
---

[Install with Helm]({{< relref "/docs/getting-started/helm" >}}) → choose how a proposed change reaches apply.

## Three core scenarios

1. **[Direct apply]({{< relref "/docs/tutorials/direct-apply" >}})** — apply a ConfigMap update automatically and verify its value.
2. **[Apply with approval]({{< relref "/docs/tutorials/manual-approval" >}})** — inspect the saved plan and approve or reject before the target changes.
3. **[OPA governance]({{< relref "/docs/tutorials/opa-governance" >}})** — let policy select automatic apply, human review or denial.

## Extra tutorials

Plan-only labs · [Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}}) · [Infracost]({{< relref "/docs/tutorials/infracost-review" >}})

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

### Build your own integration

- [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) — register a new alias and run a second stack.
- [Build a custom runner image]({{< relref "/docs/tutorials/custom-runner" >}}) — add tools or bring your own base image.
- [Execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}) — commands, transport and authorization.

### Release-based and integration guides

- [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}})
- [Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}})
- [Migrate a GitHub Actions pipeline]({{< relref "/docs/tutorials/migrate-github-actions" >}})
- [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}})

[EKS prerequisites]({{< relref "/docs/getting-started/eks" >}}) · [Kind regression suite]({{< relref "/docs/operations/kind-test-suite" >}})

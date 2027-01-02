---
title: "Historical guide · v0.9.0"
linkTitle: "Historical guide · v0.9.0"
weight: 19
description: Request a group of stacks, trace an output change and decide when it is safe to proceed.
---

**Using v0.9.2?** Start with [Your first Composition on Kind]({{< relref "/docs/getting-started/composition-kind" >}}). Already running 0.9.0? See [how to upgrade]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}}) and [how to read the new status]({{< relref "/docs/reference/operator-cli#operational-status" >}}). The examples below retain the v0.9.0 requirements.

**[Controller v0.9.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0)** · **Composition and Output Contracts V2 are disabled by default.** You can keep operating direct stacks using your existing integrations. The [quickstart]({{< relref "/docs/getting-started/quickstart" >}}) teaches the base workflow. It does not install these extensions.

[Install the v0.9.0 CLI for Linux, Windows or macOS]({{< relref "/docs/platform-090/installation#cli" >}})

| I want to… | Start here | What I should see |
|---|---|---|
| Request a database or a web environment | [Submit one composition]({{< relref "/docs/platform-090/composition" >}}) | One parent, a row for each child and the next actor |
| Find which service needs a check after a network change | [Read output impact]({{< relref "/docs/platform-090/impact" >}}) | Separate impact and Check results for each consumer |
| Prepare a destination or return to 0.8.7 | [Operator checklist]({{< relref "/docs/platform-090/installation" >}}) | Verified profile, permissions and a safe stopping point |

## Start in an isolated test destination

Use `kubectl` with a trusted context and the matching Controller CLI. For a source review, use Go 1.26.12 and run this from the root of the [reviewed checkout](https://github.com/iacstack/iac-stack-controller/tree/a9a4388f424331988d95db924b5165f1f4cdeb76). A temporary directory keeps your installed plugin intact. Use a fresh shell without other plugins shadowing this one.

```sh
BIN=$(mktemp -d)
go build -mod=readonly -o "$BIN/kubectl-iacstack" ./cmd/iacstack
export PATH="$BIN:$PATH"
kubectl iacstack composition --help
```

To try the API without an installed cluster, point `KUBEBUILDER_ASSETS` at the local Kubernetes 1.33 envtest binaries `kube-apiserver` and `etcd`, with `kubectl` on PATH. From the checkout root, run the test below. It starts a disposable API, installs CRDs and checks the database request and an impact query on a local graph. Expect `PASS` and `envtest stopped`. `SKIP` means a prerequisite was missing. The test has no workflow engine and shuts down its API on exit. The interactive examples that follow require a managed test installation.

```sh
go test -mod=readonly -count=1 -v ./tests/contract -run '^TestLocalPlatformPlugin$'
```

Ask the platform owner for the context, installation namespace, target namespace and approved configuration revision. In these examples the manager runs in `platform` and the work belongs in `payments`. Stop if the current context differs from the approved one. Keep both namespace choices outside the request.

```sh
kubectl config current-context
export IACSTACK_INSTALLATION_NAMESPACE=platform
kubectl -n "$IACSTACK_INSTALLATION_NAMESPACE" get configmap iacstack-capabilities -o jsonpath='{.data.capabilities\.json}'
```

Read `iacstack.io/capabilities/v1`. Expect `controllerVersion=v0.9.0`, the agreed `configRevision`, the **string** `"history":"disabled"` and a UTC `readyUntil` in the next 180 seconds. The leader refreshes the record every minute. A direct-only installation can lack this ConfigMap.

- For a catalog request, require `composition=v1alpha1` and `catalog=v1`. For output impact, require `outputContracts=v2`. Enable each independently.
- If the record is missing, forbidden, expired or inconsistent, stop the affected path. Ask the operator to check the leader, clock, revision and named GET permission. Never switch destination or resubmit in another format.

## What was tested

The Controller and CLI were exercised in disposable Kind clusters with Argo Workflows and Tekton Pipelines, each with Terraform and OpenTofu. The labs verified effects on controlled fixtures. EKS, AWS resources and an integrated Backstage deployment were outside this validation. Check the portal's own compatibility before connecting it. The [contract samples](https://github.com/iacstack/iac-stack-controller/tree/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1) use synthetic commits and timestamps. Never copy their clock or credentials into a live installation.

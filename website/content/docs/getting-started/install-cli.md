---
title: Install kubectl iacstack
description: Verify and install the operator plugin for Kubernetes.
weight: 11
---

**v0.8.0** · [Download the plugin and checksums](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0).

Use Bash in an empty directory on Linux or WSL x86-64. You need kubectl, unzip and sha256sum. You can skip Go, cloning the repository and installing the Argo CLI.

## 1. Verify the download {#plugin-download}

Save these two files from [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) in that directory. Stop if either file is missing.

- [kubectl-iacstack-v0.8.0-linux-amd64.zip](https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.0/kubectl-iacstack-v0.8.0-linux-amd64.zip)
- [kubectl-iacstack-SHA256SUMS](https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.0/kubectl-iacstack-SHA256SUMS)

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Both lines must match the release digest. Stop on any difference.

## 2. Install and verify {#plugin-install}

Extract the executable and notices into a new directory. Put it first on PATH in this terminal.

```bash
BIN="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$BIN"
mkdir -p "$BIN"
unzip -q "$ASSET" -d "$BIN"
chmod +x "$BIN/kubectl-iacstack"
export PATH="$BIN:$PATH"
kubectl plugin list
kubectl iacstack version
test "$(kubectl iacstack version)" = "kubectl-iacstack $VERSION"
kubectl iacstack --help
```

Expect a single `kubectl-iacstack` and `kubectl-iacstack v0.8.0`. Resolve duplicate plugins before continuing. In a new terminal, add the same directory to PATH again.

## Other platforms {#plugin-related}

Continue with [existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}), [Kind]({{< relref "/docs/getting-started/quickstart" >}}) or [EKS]({{< relref "/docs/eks-labs/s3" >}}). See the [CLI reference]({{< relref "/docs/reference/operator-cli" >}}#install) for other platforms.

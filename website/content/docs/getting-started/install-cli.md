---
title: Install kubectl iacstack
description: Verify and install the operator plugin for Kubernetes.
weight: 11
---


Run in an empty directory on Linux or WSL amd64 or ARM64. If `kubectl iacstack version` already prints `kubectl-iacstack v0.8.6`, skip installation. You need Bash, curl, kubectl, unzip and sha256sum.

## 1. Verify the download {#plugin-download}

Download both [release files](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.6) and verify the ZIP. Stop if the checksum differs.

On Linux ARM64 download `kubectl-iacstack-v0.8.6-linux-arm64.zip` and replace `linux-amd64` with `linux-arm64` in `ASSET`. Verify the checksum before installation.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.6
for file in kubectl-iacstack-v0.8.6-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.6
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

## 2. Install and verify {#plugin-install}

Extract into a new directory and check the version. In a new terminal, export the same PATH again.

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
```

Expect one plugin and `kubectl-iacstack v0.8.6`. Resolve duplicate plugins before continuing.

## Other platforms {#plugin-related}

Continue with [existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}), [Kind]({{< relref "/docs/getting-started/quickstart" >}}) or [EKS]({{< relref "/docs/eks-labs/s3" >}}). See the [CLI reference]({{< relref "/docs/reference/operator-cli" >}}#install) for other platforms.

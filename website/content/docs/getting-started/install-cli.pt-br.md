---
title: Instale o kubectl iacstack
description: Verifique e instale o plugin de operação para Kubernetes.
weight: 11
---


Use uma pasta vazia no Linux ou WSL amd64 ou ARM64. Se `kubectl iacstack version` já mostra `kubectl-iacstack v0.8.6`, pule a instalação. Tenha Bash, curl, kubectl, unzip e sha256sum instalados.

## 1. Verifique o download {#plugin-download}

Baixe os dois [arquivos da release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.6) e confira o ZIP. Pare se o checksum divergir.

No Linux ARM64, use `kubectl-iacstack-v0.8.6-linux-arm64.zip` no download e troque `linux-amd64` por `linux-arm64` em `ASSET`. Confira o checksum antes de instalar.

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

## 2. Instale e confira {#plugin-install}

Extraia em uma pasta nova e confira a versão. Em outro terminal, exporte o mesmo PATH novamente.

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

Confira se há um só plugin e se a versão é `kubectl-iacstack v0.8.6`. Resolva duplicações antes de continuar.

## Outras plataformas {#plugin-related}

Continue em [Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}), [Kind]({{< relref "/docs/getting-started/quickstart" >}}) ou [EKS]({{< relref "/docs/eks-labs/s3" >}}). Para outras plataformas, consulte a [referência da CLI]({{< relref "/docs/reference/operator-cli" >}}#install).

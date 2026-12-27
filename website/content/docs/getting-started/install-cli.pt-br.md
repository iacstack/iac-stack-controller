---
title: Instale o kubectl iacstack
description: Verifique e instale o plugin de operação para Kubernetes.
weight: 11
---

**v0.8.0** · [Baixe o plugin e os checksums](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0).

Abra o Bash em um diretório vazio no Linux ou WSL x86-64. Você precisa de kubectl, unzip e sha256sum. Pode prosseguir sem Go, clone do repositório ou CLI do Argo.

## 1. Verifique o download {#plugin-download}

Salve estes dois arquivos de [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) nesse diretório. Pare se algum estiver ausente.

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

As duas linhas devem coincidir com o digest da release. Pare se houver diferença.

## 2. Instale e confira {#plugin-install}

Extraia o executável e os avisos de licença em um novo diretório. Coloque esse diretório no início do PATH neste terminal.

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

Confira se há um único `kubectl-iacstack` e se aparece `kubectl-iacstack v0.8.0`. Resolva duplicações antes de continuar. Em outro terminal, inclua o mesmo diretório no PATH novamente.

## Outras plataformas {#plugin-related}

Continue em [Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}), [Kind]({{< relref "/docs/getting-started/quickstart" >}}) ou [EKS]({{< relref "/docs/eks-labs/s3" >}}). Para outras plataformas, consulte a [referência da CLI]({{< relref "/docs/reference/operator-cli" >}}#install).

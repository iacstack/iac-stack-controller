---
title: Instale com um manifesto local do Krew
description: Confira o manifesto e o ZIP antes de instalar, atualizar ou restaurar o plugin do kubectl.
weight: 14
---

**v0.9.2.** Baixe `iacstack.yaml` [nesta release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.2). O envio ao índice Krew aguarda decisão. A [instalação direta por ZIP]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) continua como caminho principal.

## 1. Confira o ambiente

O exemplo usa Bash em Linux AMD64 com kubectl, [Krew](https://krew.sigs.k8s.io/docs/user-guide/setup/install/) e `sha256sum`. Comece em um diretório vazio. Confira que `iacstack` está ausente. Retire do PATH deste terminal qualquer wrapper antigo ou diretório da instalação por ZIP.

```bash
kubectl krew version
kubectl krew list
kubectl plugin list
```

Para outras plataformas, confira os [alvos do cliente Krew](https://github.com/kubernetes-sigs/krew/releases) e os arquivos da release do controller. No Windows é preciso ter permissão para criar links simbólicos. Se faltar essa permissão, use o ZIP direto.

## 2. Verifique os dois arquivos

Baixe os arquivos abaixo da **mesma** [release do GitHub](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.2). O exemplo usa a v0.9.2. Pare se a release ou algum arquivo estiver ausente.

- `iacstack.yaml`
- `kubectl-iacstack-v0.9.2-linux-amd64.zip`
- `kubectl-iacstack-SHA256SUMS`

Compare o hash da lista de checksums com o digest nas notas da release. Depois verifique o manifesto e o ZIP exatos.

```bash
set -e
VERSION=v0.9.2
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum kubectl-iacstack-SHA256SUMS
```

```bash
grep -Fx "$(sha256sum iacstack.yaml)" kubectl-iacstack-SHA256SUMS
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Exija as duas linhas correspondentes. Confira `iacstack.yaml`. O seletor Linux AMD64 deve apontar para o mesmo ZIP versionado e digest. Este arquivo configura o Krew. Nunca o aplique ao Kubernetes.

## 3. Instale e confira

Use as [opções de instalação local](https://krew.sigs.k8s.io/docs/developer-guide/testing-locally/) com os dois arquivos verificados. Assim o executável, os avisos e o registro de origem ficam juntos.

```bash
kubectl krew install --manifest=iacstack.yaml --archive="$ASSET" --no-update-index
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

Confira se há um único plugin ativo e se aparece `kubectl-iacstack v0.9.2`. Verifique o contexto e as permissões antes de seguir o [guia do operador]({{< relref "/docs/reference/operator-cli" >}}).

## 4. Atualize ou restaure

Guarde os arquivos anteriores para restauração. Primeiro verifique o novo manifesto, os checksums e o ZIP em um diretório vazio. Ajuste `VERSION` para a tag escolhida. Confirme em `kubectl krew list` que a instalação local é a que você pretende substituir.

```bash
kubectl krew uninstall iacstack
```

Repita o passo 3 com os arquivos verificados. Para restaurar, siga o mesmo processo com a tag anterior. As [atualizações pelo índice](https://krew.sigs.k8s.io/docs/user-guide/upgrading-plugins/) valem para plugins geridos por um índice. A instalação local exige novo manifesto para cada versão.

---
title: Install from a local Krew manifest
description: Verify the manifest and archive before installing, updating or rolling back the kubectl plugin.
weight: 14
---

**v0.9.1.** Download `iacstack.yaml` from [this release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.1). There is no approved submission to the Krew index. The [direct ZIP setup]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) remains the main path.

## 1. Check the environment

This example uses Bash on Linux AMD64 with kubectl, [Krew](https://krew.sigs.k8s.io/docs/user-guide/setup/install/) and `sha256sum`. Start in an empty directory. Check that `iacstack` is absent. Remove any old wrapper or direct ZIP directory from this terminal's PATH before proceeding.

```bash
kubectl krew version
kubectl krew list
kubectl plugin list
```

For other platforms check both the [Krew client targets](https://github.com/kubernetes-sigs/krew/releases) and the controller release assets. Windows requires permission to create symbolic links. Use the direct ZIP if that permission is unavailable.

## 2. Verify both files

Download the following files from the **same** [GitHub Release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.1). This example targets v0.9.1. Stop if the release or any file is missing.

- `iacstack.yaml`
- `kubectl-iacstack-v0.9.1-linux-amd64.zip`
- `kubectl-iacstack-SHA256SUMS`

Check the checksum list itself against the digest in the release notes. Then verify the exact manifest and ZIP.

```bash
set -e
VERSION=v0.9.1
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum kubectl-iacstack-SHA256SUMS
```

```bash
grep -Fx "$(sha256sum iacstack.yaml)" kubectl-iacstack-SHA256SUMS
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Require both matching lines. Inspect `iacstack.yaml`. The Linux AMD64 selector must point to the same versioned ZIP and digest. This file configures Krew. Never apply it to Kubernetes.

## 3. Install and verify

Use the [local installation flags](https://krew.sigs.k8s.io/docs/developer-guide/testing-locally/) with both verified files. This keeps the executable, notices and provenance together.

```bash
kubectl krew install --manifest=iacstack.yaml --archive="$ASSET" --no-update-index
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

Expect one active plugin and `kubectl-iacstack v0.9.1`. Check your context and permissions before following the [operator guide]({{< relref "/docs/reference/operator-cli" >}}).

## 4. Update or roll back

Keep the previous release files for rollback. Verify the new manifest, checksums and ZIP in a fresh directory first. Set `VERSION` to the selected tag. Confirm `kubectl krew list` shows the local installation you intend to replace.

```bash
kubectl krew uninstall iacstack
```

Repeat step 3 with the verified files. To roll back, follow the same steps with the previous tag. [Index updates](https://krew.sigs.k8s.io/docs/user-guide/upgrading-plugins/) apply only to plugins managed through an index. A local installation needs a new manifest for each version.

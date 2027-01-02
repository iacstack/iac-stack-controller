---
title: Prepare a destination and plan the return to 0.8.7
linkTitle: Installation and recovery
archiveVersion: v0.9.0
weight: 1
description: Select the smallest profile, test authorization and keep a safe path back to direct stacks.
---

This guide uses v0.9.0. For the new lab, use the [v0.9.2 CLI]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). For an existing installation, see [upgrade considerations]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}}).

Start with a backed-up 0.8.7 installation or a clean test namespace. Keep the existing engine, state backend, locks, workload identities and workflow registrations under their owners' control. The controller coordinates work. The registered workflow plans, applies and verifies it.

## Install the v0.9.0 CLI {#cli}

With `kubectl` installed, open a terminal in an empty directory. Choose the OS where `kubectl` runs. Use Linux for WSL. In the [v0.9.0 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0), `amd64` means x86-64 and `arm64` means ARM64, including Apple Silicon.

| OS | ZIP for amd64 or arm64 | SHA-256 list | Local Krew manifest |
|---|---|---|---|
| Linux | `kubectl-iacstack-v0.9.0-linux-<arch>.zip` | `kubectl-iacstack-SHA256SUMS` | `iacstack.yaml` |
| Windows | `kubectl-iacstack-v0.9.0-windows-<arch>.zip` | `kubectl-iacstack-windows-SHA256SUMS` | `iacstack-windows.yaml` |
| macOS | `kubectl-iacstack-v0.9.0-darwin-<arch>.zip` | `kubectl-iacstack-darwin-SHA256SUMS` | `iacstack-darwin.yaml` |

Run only the block for your OS in a fresh shell with no other copy of the plugin on `PATH`. These commands install the CLI locally without changing your cluster.

The block checks the checksum list against the SHA-256 published on GitHub and extracts the ZIP only if its hash matches the corresponding entry. Stop if a file is missing or a check fails. For local Krew use, also check the manifest from the same row against the verified list.

### Linux, WSL and macOS

Use Bash, `curl`, `unzip` and `awk`, with `sha256sum` on Linux or `shasum` on macOS.

```bash
set -euo pipefail
VERSION=v0.9.0
case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  arm64|aarch64) arch=arm64 ;;
  *) echo "Unsupported architecture" >&2; exit 1 ;;
esac
case "$(uname -s)" in
  Linux)
    os=linux
    sums=kubectl-iacstack-SHA256SUMS
    expected=31685614c5544d41404027094d0fdf7cb581edf356606dfbd232b173c4d119fb
    hash=(sha256sum) ;;
  Darwin)
    os=darwin
    sums=kubectl-iacstack-darwin-SHA256SUMS
    expected=1594972b8540ebb1f3351949a8997eecce457e607b24a2ae28247dda47714fa8
    hash=(shasum -a 256) ;;
  *) echo "Unsupported OS" >&2; exit 1 ;;
esac
base="https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION"
asset="kubectl-iacstack-$VERSION-$os-$arch.zip"
curl -fsSL "$base/$sums" -o "$sums"
printf '%s  %s\n' "$expected" "$sums" | "${hash[@]}" -c -
awk -v file="$asset" '$2 == file {print; n++} END {if (n != 1) exit 1}' "$sums" > selected.sha256
curl -fsSL "$base/$asset" -o "$asset"
"${hash[@]}" -c selected.sha256

bin="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$bin"
mkdir -p "$bin"
unzip -q "$asset" -d "$bin"
chmod +x "$bin/kubectl-iacstack"
export PATH="$bin:$PATH"
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

### Windows

Use PowerShell 7. The Windows plugin is `kubectl-iacstack.exe`.

```powershell
$ErrorActionPreference = 'Stop'
$Version = 'v0.9.0'
$Arch = switch ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()) {
  X64 { 'amd64' }
  Arm64 { 'arm64' }
  default { throw 'Unsupported architecture' }
}
$Base = "https://github.com/iacstack/iac-stack-controller/releases/download/$Version"
$Asset = "kubectl-iacstack-$Version-windows-$Arch.zip"
$Sums = 'kubectl-iacstack-windows-SHA256SUMS'
$Expected = 'e67943474e8c4a121194da75bdf0c718f1b2f61fbb2d7c3166e4f33d24443b80'
Invoke-WebRequest "$Base/$Sums" -OutFile $Sums
if ((Get-FileHash -LiteralPath $Sums -Algorithm SHA256).Hash -ne $Expected) {
  throw 'Checksum list mismatch'
}
Invoke-WebRequest "$Base/$Asset" -OutFile $Asset
$Digest = (Get-FileHash -LiteralPath $Asset -Algorithm SHA256).Hash.ToLowerInvariant()
if ("$Digest  $Asset" -cnotin (Get-Content -LiteralPath $Sums)) { throw 'ZIP checksum mismatch' }

$Bin = Join-Path $env:LOCALAPPDATA "kubectl-iacstack/$Version"
if (Test-Path -LiteralPath $Bin) { throw 'Choose a fresh installation directory' }
Expand-Archive -LiteralPath $Asset -DestinationPath $Bin
$env:PATH = "$Bin;$env:PATH"
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

### Check the installation

Confirm that only one `kubectl-iacstack` plugin is active and the version command prints `kubectl-iacstack v0.9.0`. If a different version appears, check the order of directories on `PATH`.

The `PATH` change lasts for this session. For persistent use, add the verified directory to your user `PATH`. Keep the `legal` directory alongside the executable. To return to the previous CLI, restore its entry on `PATH`.

## Inspect before changing the cluster

From the reviewed checkout, use Helm and Python 3. These two commands render the default chart and print the rollback tool's usage. They do not install software or roll back a release.

```sh
helm template review charts/iacstack-controller -n platform --include-crds > rendered.yaml
python3 scripts/downgrade-controller.py --help
```

Expect seven CRDs with `v1alpha1` storage and both `v1alpha1` and `v1beta1` served. The source chart still points to the v0.8.6 image by default. Use a verified controller image from the intended revision and inspect the effective image and watch scope. Do not deploy this default render as v0.9.0.

| Profile | Operator preparation | Discovery |
|---|---|---|
| Direct | Both flags off. Keep existing aliases and explicit integrations. | No optional record required |
| Composition | `composition.enabled=true`, optional alpha CRD, catalog and working admission controls | `composition=v1alpha1`, `catalog=v1` |
| Output Contracts V2 | `outputContracts.enabled=true` and isolated, approved checker images pinned by digest in `outputContracts.checkerImages` | `outputContracts=v2` |
| Both | Meet both sets of prerequisites in the same reviewed revision. | All three fields enabled |

1. Inventory the existing API objects, release and state. Review the [seven CRDs](https://github.com/iacstack/iac-stack-controller/tree/a9a4388f424331988d95db924b5165f1f4cdeb76/config/crd) and update them explicitly before the controller upgrade. Helm upgrades leave installed CRDs untouched. Start with both features disabled. Check the existing stack UIDs, state keys and effects before opting in.
2. For either extension, use leader election and a unique `configRevision` for the approved configuration. Recheck the [discovery record]({{< relref "/docs/platform-090" >}}) against that revision. For V2 protect the `impact-` request prefix, immutable Check requests and status writes, including when Composition is off.
3. Composition requires Kubernetes 1.30+ with ValidatingAdmissionPolicy. Install the [optional CRD](https://github.com/iacstack/iac-stack-controller/blob/a9a4388f424331988d95db924b5165f1f4cdeb76/charts/iacstack-controller/optional/iacstackcomposition.yaml) separately. Resolve existing `iacsc-` names and `iacstack.io/composition-` marks before admission. Restrict child creation to the manager in opted-in namespaces.
4. Pin each catalog source to a full Git commit and each template to the SHA-256 of the exact bytes. Keep previous versions accessible. Also pin workload sources. The [sample values](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/install.yaml) illustrate the fields only. Provide actual volumes, mounts, integrations, checker digests and authorized identities. Protect the named catalog ConfigMap for each audience. Keep its revision synchronized with the manager.
5. Verify policy status, Fail/Deny binding and both allowed and forbidden requests before enabling writers. Require Kubernetes RBAC and separate grants for create, update, upgrade, delete and destroy. A version change needs both offerings authorized. Separate review and operations from submission. Stop new submissions if protection fails.

## Retention and removal

A composition has 1–16 children and at most 64 local dependency edges. It stages suspended children before release. Ordinary parent DELETE retains them suspended and can leave infrastructure costs. Avoid deleting children to clear a blocked parent.

A separate irreversible teardown of a live Ready parent requires `spec.teardown.mode=Destroy`, its exact `parentUID` and current `renderDigest`, an authorized offering with `allowDestroy` and only Continuous children with Destroy policy. Review dependencies and approvals. Destruction proceeds one at a time in reverse order. At `TeardownBlocked` inspect external dependents first. After removing a blocker under change control, allow the periodic five-minute reconciliation to run. Check the last native UID, sequence, closure and actual effect before intervening. Never force a finalizer or replay a completed step.

## Return to 0.8.7

Freeze **all** writers, including GitOps and portal submissions. Drain requests, checks, claims and pending deliveries. Resolve every uncertain outcome. Inventory both API versions across namespaces. Keep the updated CRDs. A live parent, marked child, incompatible finalizer, V2 filter or state, experimental history or incomplete inventory can prevent rollback.

Only under exclusive control, stop the manager and verify zero replicas. Use the [guarded procedure](https://github.com/iacstack/iac-stack-controller/blob/a9a4388f424331988d95db924b5165f1f4cdeb76/docs/platform-090-en.md#migration-and-supported-downgrade) with an independently verified 0.8.7 chart and compatible values. The guard checks twice and can actually invoke Helm. It cannot lock out another writer. On refusal, resolve forward on a compatible version. On lost response, inspect the live Helm revision first. Verify UIDs, backend lineage and unchanged effects before resuming. Never delete CRDs to force the transition.

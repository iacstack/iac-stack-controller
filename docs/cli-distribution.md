# Standalone kubectl plugin

## Install the v0.9.0 CLI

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

The operator uses
kubectl, its current context and Kubernetes RBAC. Argo artifact downloads
also require a trusted HTTPS endpoint and token as described in the
[operator guide](../website/content/docs/reference/operator-cli.md).

## Earlier installation guide

Download the archive for your platform and `kubectl-iacstack-SHA256SUMS` from the [same v0.8.5 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5). The [local Krew route](../website/content/docs/getting-started/krew.md) uses its `iacstack.yaml` manifest. Public index submission is separate.

## Release and acceptance

For v0.9.0 follow the [platform pair procedure](delivery-workflows.md#controller-v090-on-github).
Each OS has its own checksum list and local Krew manifest.

For 0.8.5, see the [maintainer-dispatched hosted workflow](release-cycle.md#manual-distribution-for-v085). It checks all six ZIP archives and replays the offline contracts with Linux amd64. Cross-compilation alone does not validate native execution on the other platforms.

### Private release workflow for other versions

1. Select `cliPlatforms` in the approved G1 scope. The supported build targets
   are `linux/amd64`, `linux/arm64`, `darwin/amd64`, `darwin/arm64`,
   `windows/amd64` and `windows/arm64`. Include only targets with private
   acceptance capacity. Missing or duplicate targets block staging.
2. The existing stage compiles each plugin once from the frozen candidate.
   Use the approved Go toolchain and clean caches. Each ZIP includes the
   executable, target-specific legal tree, Go module/build information and
   provenance bound to the candidate, tree, producer attempt and binary digest.
   The private bundle inventory covers the ZIPs, the SHA-256 list and
   `iacstack.yaml` under `bundle/kubectl-plugin/`. The Krew manifest selects
   each approved platform and points to its versioned ZIP URL and
   archive SHA-256. The checksum list covers all the ZIPs and that manifest.
   No signing or notarization claim is made for these ZIPs.
3. Use the same private ZIPs and checksum list under
   `bundle/kubectl-plugin/` for clean installation on each selected platform.
   Follow the extraction and discovery steps above, without a source checkout,
   Go or a preinstalled wrapper. Verify the active path, help and exact version.
   Include a `cliReports` map in the existing `acceptance.json`. Each key is
   the G1 platform and each value is the SHA-256 of its actual private JSON
   report under `reports/<sha256>`. Include `platform`, `version`,
   `candidateSHA`, `assetSHA256`, `status`, `cleanInstall`, `pluginDiscovered`,
   `helpVerified` and `versionVerified` with native evidence. Only PASS and
   four true assertions qualify. Review target-specific dependency, security,
   license and source inputs alongside existing acceptance evidence.
4. Inspect `cliAssets` in the exact G2 packet. Publication requires
   `standaloneCLIReviewed` in addition to the existing human decisions.
   The existing Latest job uses the restricted group and reads the approved
   assets from the protected mount after registry promotion. It uploads only
   the verified names to the matching draft. Retry after inspecting any
   failures. Identical completed uploads are reused. Conflicting or unexpected
   assets block publication. Verify the release downloads from an anonymous
   client and repeat discovery after publication.
5. Review the [Krew manifest](https://krew.sigs.k8s.io/docs/developer-guide/plugin-manifest/)
   under `bundle/kubectl-plugin/iacstack.yaml`. The gate regenerates its canonical
   contents from the exact tag, approved platforms and actual archive hashes.
   It checks the embedded binary digest, source revision, tree, producing run
   and attempt, Go build target and required legal files. G2 binds
   `iacstack.yaml`, the ZIPs and their checksum list in `cliAssets`. The same
   map must reach `promotion.json` and match the private bundle before Latest.
6. Optional [local Krew validation](https://krew.sigs.k8s.io/docs/developer-guide/testing-locally/)
   uses the manifest and native ZIP together on a clean machine with Krew.
   Verify both against the reviewed checksum list first. Keep the installation
   separate from the direct ZIP test so PATH cannot mask a failure. Confirm
   plugin discovery, version, help and the installed legal directory.
   Record host, architecture, client version, asset digests and actual results
   in the private report. A cross-platform selector test alone provides no
   native execution evidence. Re-test from public downloads after promotion.
   The pipeline never writes an index. A local manifest update requires
   verifying the next release, removing the prior Krew install and installing
   the new manifest. Preserve the prior release for rollback.

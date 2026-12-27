# Standalone kubectl plugin

Download the archive for your platform and `kubectl-iacstack-SHA256SUMS` from the [same v0.8.5 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5). The [local Krew route](../website/content/docs/getting-started/krew.md) uses its `iacstack.yaml` manifest. Public index submission is separate.

## Install from an approved release

Use a clean directory and an existing kubectl installation. Choose the exact
stable tag and platform listed in the release notes. Check the archive SHA-256
against the corresponding entry in the checksum file. Keep the bundled notices
with the installation.

### Linux and macOS

Use Bash, curl, unzip and sha256sum or shasum. Set VERSION to the selected
tag in this shell.

```bash
set -euo pipefail
: "${VERSION:?Set VERSION to the reviewed GitHub Release tag}"
case "$(uname -s)" in Linux) os=linux ;; Darwin) os=darwin ;; *) exit 1 ;; esac
case "$(uname -m)" in x86_64) arch=amd64 ;; arm64|aarch64) arch=arm64 ;; *) exit 1 ;; esac
base="https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION"
asset="kubectl-iacstack-$VERSION-$os-$arch.zip"
curl -fLSs "$base/$asset" -o "$asset"
curl -fLSs "$base/kubectl-iacstack-SHA256SUMS" -o kubectl-iacstack-SHA256SUMS
awk -v file="$asset" '$2 == file {print; n++} END {if (n != 1) exit 1}' kubectl-iacstack-SHA256SUMS > selected.sha256
cat selected.sha256
if command -v sha256sum >/dev/null; then sha256sum -c selected.sha256; else shasum -a 256 -c selected.sha256; fi
```

Confirm that the selected archive passed checksum verification. Extract into a new
version-specific directory. Keep the previous directory until the upgrade
has been verified.

```bash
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

Use PowerShell 7. Set `$Version` to the reviewed tag.

```powershell
$ErrorActionPreference = 'Stop'
if (!$Version) { throw 'Set $Version to the reviewed GitHub Release tag' }
$Arch = switch ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()) {
  X64 { 'amd64' }
  Arm64 { 'arm64' }
  default { throw 'Unsupported architecture' }
}
$Base = "https://github.com/iacstack/iac-stack-controller/releases/download/$Version"
$Asset = "kubectl-iacstack-$Version-windows-$Arch.zip"
Invoke-WebRequest "$Base/$Asset" -OutFile $Asset
Invoke-WebRequest "$Base/kubectl-iacstack-SHA256SUMS" -OutFile kubectl-iacstack-SHA256SUMS
$Digest = (Get-FileHash $Asset -Algorithm SHA256).Hash.ToLowerInvariant()
if ("$Digest  $Asset" -cnotin (Get-Content kubectl-iacstack-SHA256SUMS)) { throw 'Checksum mismatch' }
$Digest
```

Compare the printed digest with the matching release checksum before extraction.

```powershell
$Bin = Join-Path $env:LOCALAPPDATA "kubectl-iacstack/$Version"
if (Test-Path $Bin) { throw 'Choose a fresh installation directory' }
Expand-Archive -LiteralPath $Asset -DestinationPath $Bin
$env:PATH = "$Bin;$env:PATH"
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

Expect one active `kubectl-iacstack` plugin and the selected tag. Check PATH
order for an older shell wrapper if discovery or version differs. PATH changes
above apply to the current shell. Set the verified directory in the user PATH
for persistent use. Restore the earlier entry to roll back. The operator uses
kubectl, its current context and Kubernetes RBAC. Argo artifact downloads
also require a trusted HTTPS endpoint and token as described in the
[operator guide](../website/content/docs/reference/operator-cli.md).

## Release and acceptance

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

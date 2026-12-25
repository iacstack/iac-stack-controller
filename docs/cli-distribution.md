# Standalone kubectl plugin

Development contract for the [Controller release workflow](release-cycle.md).
The v0.6.0 release predates these assets. Check the selected GitHub Release
for the target archive, checksum file and G2 reference before following these
instructions. The Krew index submission remains a separate decision.

## Install from an approved release

Use a clean directory and an existing kubectl installation. Choose the exact
stable tag and platform listed in the release notes. Check the archive SHA-256
against the release notes and the linked G2 packet. Keep the bundled notices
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

Confirm the reported digest with the one in G2. Extract into a new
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

Compare the printed digest with G2 before extraction.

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

1. Select `cliPlatforms` in the approved G1 scope. The supported build targets
   are `linux/amd64`, `linux/arm64`, `darwin/amd64`, `darwin/arm64`,
   `windows/amd64` and `windows/arm64`. Include only targets with private
   acceptance capacity. Missing or duplicate targets block staging.
2. The existing stage compiles each plugin once from the frozen candidate.
   Use the approved Go toolchain and clean caches. Each ZIP includes the
   executable, target-specific legal tree, Go module/build information and
   provenance bound to the candidate, tree, producer attempt and binary digest.
   The private bundle inventory covers the ZIPs, SHA-256 list and a proposed
   Krew manifest. No signing or notarization claim is made for these ZIPs.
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
5. Review the private [Krew manifest](https://krew.sigs.k8s.io/docs/developer-guide/plugin-manifest/)
   at `bundle/iacstack.yaml`. Its platform selectors, URLs and hashes come from
   the proposed release. Test it against the published assets only after
   promotion. Krew installation requires the Krew client and a published
   index entry. This workflow does not submit an entry.

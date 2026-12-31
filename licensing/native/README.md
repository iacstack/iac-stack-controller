# Native Linux runner inventories

The v0.8.6 index covers the candidate Dockerfile on Linux amd64 and arm64. It does not authorize a binary release. Keep the existing 0.8.5 source index and its receipts bound to that version.

* `observed-images.json` binds each engine to an upstream index, native manifest, binary, module inventory and notice digest. Verify each extracted engine against the matching official release ZIP before collecting licenses. Run `go version -m` on each binary and use `scripts/engine-license-inventory.py` with the exact upstream commit ZIP, Go LICENSE/PATENTS, module checksums and a new notices directory. The two architectures produced byte-identical notice files for each engine. Only the notice file is shared.
* `ansible.lock` lists permitted wheel hashes. `python.json` binds those wheels to the original source distributions and the legal files included with each wheel. The lockfile 0.12.2 wheel omits the license. Its corresponding source supplies `LICENSES/lockfile-0.12.2.txt`. Keep the Python interpreter and operating system review separate.
* `archive-sizes.json` binds each application source archive size to its SHA-256. Use `python3 -B scripts/collect-native-runner-sources.py --include-system --output "$PRIVATE/runner-sources" --fetch` in a fresh directory or pass a verified content-addressed directory with `--cache`. Check SHA256SUMS from that output directory. The delivery includes the interpreter and pip sources in `python-runtime.json`. Omitting `--include-system` produces only the application subset for development.
* `systems.json` records installed package versions, copyright hashes and source relationships observed on [both native runners](https://github.com/iacstack/iac-stack-controller/actions/runs/52205938276). The collector selects exact Debian source pairs, including Built-Using and Static-Built-Using, from the previous index and the new descriptors. It checks each original archive and Debian patch against its descriptor. This checks SHA-256 and size, without claiming a signature review. Refresh pins through review if an image changes. The private build and acceptance jobs independently export each container filesystem and compare the whole inventory.
* Each native CI job checks its own CLI, Helm package and loaded images. It keeps binaries local. The OCI preview job combines only verified descriptors. Its index digests identify a test run. They must never substitute for a staged release.
* On authorized private storage, `python3 -B .github/ci/native-oci.py assemble "$NATIVE" "$BUNDLE"` consumes per-target layouts under `$NATIVE/amd64` and `$NATIVE/arm64`, with GITHUB_SHA set to the producer revision. Recheck each native inventory against the corresponding image config. Preserve the Debian copyright and source pairs, including Built-Using, and review Python interpreter, pip, wheel and native library sources before completing the source archive.

A reviewed distribution requires the exact private outputs, complete corresponding sources, security and acceptance evidence, and the maintainer's approval of the resulting packet. Use the protected [release cycle](../../docs/release-cycle.md) for v0.8.6.

## kubectl v1.36.8+iacstack.1 in the v0.9.0 runners

`kubectl.json` pins the registry index, two Linux manifests, copied layers,
upstream and patched binary checksums, source archives, linked modules and upstream
paths. `kubectl-NOTICES.txt` keeps each distinct legal text once and maps it
to every original path. The set includes extra vendor terms for completeness.
The build installs it under `/usr/share/licenses/iacstack/` alongside the
existing notices. Kubernetes and Go sources are part of `--include-system`.

The stock Linux binaries still had fixable findings in Go, x/net and
OpenTelemetry. The identified downstream build uses upstream Kubernetes
v1.36.8 (one minor ahead of the Kind v1.35 API), Go 1.26.12 and six
whole module trees from the authenticated Controller module cache.
The recipe updates the temporary workspace and vendor index together.
It compiles only cmd/kubectl and marks the tree as modified.

For offline reproduction, prepare a private directory with the exact inputs.
Save the pinned registry index as `index.json`. For each CPU (`amd64` or
`arm64`), save its raw manifest as `<cpu>.json`, the final compressed layer as
`<cpu>.layer` and the regular `bin/kubectl` file as `kubectl-<cpu>`. Independently
compare each binary with its `publishedChecksum` URL. Confirm the upstream
tag's commit. Save the source archives from the indexed URLs as
`kubernetes.tar.gz` and `go.src.tar.gz`, checking the latter against the
[Go download metadata](https://go.dev/dl/?mode=json&include=all).

```sh
# Preload go.mod and go.sum with go mod download before going offline.
export GOPROXY=off GOTOOLCHAIN=local
for cpu in amd64 arm64; do
  bash scripts/build-kubectl.sh "$cpu" "$INPUT/rebuilt-$cpu" "$INPUT/kubernetes.tar.gz"
done
while read -r name version pin; do
  cp "$(go env GOMODCACHE)/cache/download/$name/@v/$version.zip" "$INPUT/$pin.zip"
done < <(awk '/^MODULES$/{exit} /^golang.org|^go.opentelemetry.io/{print}' scripts/build-kubectl.sh)
python3 -B scripts/kubectl-inventory.py "$INPUT" "$OUTPUT"
cmp "$OUTPUT/kubectl.json" licensing/native/kubectl.json
cmp "$OUTPUT/kubectl-NOTICES.txt" licensing/native/kubectl-NOTICES.txt
```

The generator reads Go build metadata without executing either binary.
The native producer and acceptance jobs check both hashes again against the
actual flattened filesystems of Terraform, OpenTofu and Ansible. A changed
toolchain, dependency, source or legal text requires new review.

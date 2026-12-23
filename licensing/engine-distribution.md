# Embedded engines: bounded source and notice evidence

This record covers the unmodified, separate Terraform and OpenTofu executables copied by the root Dockerfile. The recorded binary inspection is **linux/amd64 only**. The same upstream versions are now pinned to their observed OCI index digests; other architectures in those indexes have not been qualified by this inspection. Engine and module license conclusions remain `NOASSERTION`. This evidence does not approve a release or classify the complete runner image as Apache-2.0.

| Engine | Exact engine source commit | Embedded module records | Preserved legal files |
| --- | --- | ---: | ---: |
| Terraform 1.17.2 | `ae094fc0ee6d4f3d2a990b40ac48a6d2dbaeb53e` | 248 public modules + 10 local replacements | 358 |
| OpenTofu 1.13.11 | `6658f545663281227105d6de888dacedc2010bd2` | 244 public modules | 333 |

The adjacent `engines/observed-images.json` binds the observed image index and linux/amd64 manifest digests, binary hashes, inventory hashes and verbatim notice hashes. The per-engine JSON files retain the original module identity and every replacement identity, public source URL, embedded `h1:` hash, complete module ZIP SHA-256 and all discovered nested legal-file paths/hashes. The Terraform local modules are bound to their actual paths and module declarations in the verified engine source archive, rather than to fictitious proxy versions. OpenTofu's HCL replacement is recorded explicitly.

## What was checked

The Terraform binary hash matches the Linux amd64 ZIP downloaded from the official HashiCorp release endpoint and checked against its published SHA256SUMS (no signature or reproducible-build claim). OpenTofu's embedded VCS commit matches its source archive commit. Both engine source ZIPs were downloaded at those commits and hashed. Public module ZIPs were checked using Go's directory-hash algorithm against each executable's embedded `h1:` value. This establishes the recorded input identities; it does not prove that a source rebuild produces the supplied executable.

The notice files preserve every identified root/nested LICENSE, LICENCE, COPYING, COPYRIGHT, NOTICE, PATENTS and AUTHORS file, with boundaries and hashes. Each upstream body is copied byte for byte. Go runtime LICENSE and PATENTS were fetched from the actual embedded toolchain tags (Go 1.26.10 for Terraform; Go 1.27.4 for OpenTofu). The corresponding runner target copies only its engine's notice aggregate. Upstream repository files and historical artifacts remain intact.

## Reproduce the bounded collection

Use the exact engine binary from the selected image. Run `go version -m ENGINE_BINARY > buildinfo.txt`. Download the engine source archive and actual Go legal files from the URLs recorded in its inventory. Download public module ZIPs into a dedicated cache, or explicitly permit public proxy fetches:

```bash
python3 scripts/engine-license-inventory.py \
  --buildinfo buildinfo.txt --binary ENGINE_BINARY \
  --engine ENGINE --engine-version ENGINE_VERSION \
  --cache CACHE_DIRECTORY --fetch \
  --engine-source EXACT_ENGINE_SOURCE.zip \
  --engine-source-sha256 EXPECTED_SHA256 \
  --engine-source-commit EXACT_COMMIT \
  --engine-source-url EXACT_PUBLIC_URL \
  --go-license EXACT_GO_LICENSE --go-patents EXACT_GO_PATENTS \
  --output NEW_inventory.json --notices-directory NEW_notices \
  --notice-bundle NEW_NOTICES.txt --source-bundle NEW_component-source.tar.gz
```

All output paths must be fresh. Without `--fetch` the collector only uses cached module ZIPs and rechecks their embedded checksums. It does not use credentials, change TLS verification or execute an engine. Its private component archive contains the exact engine source ZIP, complete public module ZIPs, the notice set, the Go runtime legal files and `SOURCE_BUILD_NOTES`. Use the recorded exact Go version and upstream build instructions from that source tree. Compiler sources, proxy metadata and extra build/test dependencies may still be required. No upstream engine rebuild, offline engine build or binary equivalence has been demonstrated.

## Distribution boundaries still requiring review

Terraform's [exact BUSL-1.1 text and Additional Use Grant](https://github.com/hashicorp/terraform/blob/ae094fc0ee6d4f3d2a990b40ac48a6d2dbaeb53e/LICENSE) and OpenTofu's [MPL-2.0 text](https://github.com/opentofu/opentofu/blob/6658f545663281227105d6de888dacedc2010bd2/LICENSE) remain their own terms. The collector neither resolves business-use restrictions nor decides legal compatibility or the source-delivery method required for an intended distribution. Module sources/notices are evidence, not a blanket permission.

The project's `package-corresponding-source.sh` packages the project's source and linked project Go modules. It **does not include these separate engine component archives or complete Debian/base-image sources**. Paired OCI source transport validates and serves the archive it receives; successful transport does not make an incomplete archive legally complete. The engine component archives collected during audit are private and are not yet a public source-delivery commitment. Before a runner release, bind the final executable/platform to a reviewed component source/notice set and implement/verify the required public source delivery. Keep release review blocked while this remains unresolved.

An earlier local image sample contained package copyright material for 6/6 installed controller packages and 116/116 runner packages, mapping respectively to 5 and 81 exact Debian source-package/version pairs. Those numbers concern that sample, not a new v0.5.0 image. That earlier sample map proposed descriptor URLs; this engine collector itself did not verify or assemble OS sources. Separate OS collections must retain their own artifact identity and verification record. Rebuild the final images, preserve their component notices, inventory their exact installed package versions, and check the applicable source obligations and delivery.

The frontend review is separate. The official site build guard removes only the three unused optional PlantUML/Prism static assets when their effective flags are false and no built asset consumes them. It retains upstream theme files/history and refuses enabled optional features until reviewed. Bootstrap, Font Awesome/fonts, jQuery, npm and other retained components still need their own artifact-specific notice/source review; this exclusion is not full frontend clearance.

This work does not grant permission for historical Policy Gate executables or change the qualified historical example ZIP. The maintainer's own-material rights attestation does not extend to upstream material. `licensing/release-review.json` remains the fail-closed release gate; only the appropriate reviewer can resolve the remaining rights, intended-use, artifact and public-source questions.

Current own-project licensing is Apache-2.0; earlier grants remain historical. Apache does not impose a source-publication requirement on the project's own binaries. The retained paired-source pipeline is release/provenance policy. These facts do not remove source or notice conditions imposed by actual upstream engine/OS components. See [transition rationale](apache-transition.md).

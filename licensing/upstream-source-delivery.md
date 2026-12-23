# Upstream sources in Controller release bundles

The project-authored Controller code is Apache-2.0. Separate executables,
libraries and OS files retain their own terms. This procedure supplies the
indexed upstream sources alongside the three official `linux/amd64` images:
`controller`, `runner-terraform` and `runner-opentofu`. It does not cover an
optional Day2 extension, a downloaded Policy Gate binary, another architecture
or a future base-image inventory.

`upstream-source-index.json` records original public URLs, exact sizes and
SHA-256 values. Its bounded set contains two engine sources, their complete
module archives, and 148 Debian source sets (including declared Built-Using
sources). The 859 files total 1,108,872,743 bytes. Debian descriptors, originals,
signatures and patches keep their original filenames together. Nothing is
rebuilt, executed or unpacked by the collector.

## Package and inspect

The normal `scripts/package-corresponding-source.sh` includes these verified
copies at `source/corresponding-source-upstream/` when the Controller index is
present. The source tar also retains the project source, vendor directory,
complete linked Go module ZIPs, authentic selected Go module metadata, notices,
build/install scripts and `SOURCE_BUILD_NOTES`.

The original component archives are the preferred input forms, rather than a
list of URLs offered in place of source. Preserve their individual terms and
build instructions. The source tar and the source OCI delivery carry the same
copies. The existing source-first publication step must verify anonymous access
before publishing the non-source artifacts. A private packaging receipt alone
does not demonstrate that public access has happened.

To exercise only the collector in a **fresh** local directory:

```sh
python3 -B scripts/collect-upstream-sources.py \
  --index licensing/upstream-source-index.json \
  --output /absolute/fresh/upstream-sources --fetch
```

Only anonymous HTTPS at the listed official public hosts is accepted. A verified
read-only content-addressed cache is optional: pass `--cache /absolute/cache`,
whose filenames are the indexed SHA-256 values. Every use checks size and hash;
a corrupt cached entry fails instead of silently fetching a replacement. The
cache, output and their ancestors must not be symlinks. No credentials, proxy
environment, cookies, local source paths or expiring CDN URLs are recorded.
HTTP concurrency is two, each file is at most 512 MiB, and the indexed payload
is limited to 2 GiB. Transfers have time limits and incomplete outputs fail.

For normal packaging, `IACSTACK_UPSTREAM_SOURCE_CACHE` selects that optional
cache. `IACSTACK_SOURCE_OFFLINE=1` refuses public fetches and requires all source
and Go metadata inputs locally. Neither variable changes the required hashes,
source contents or final artifact checks.

## Bind the final artifacts

After packaging and before the workflow can upload its bundle,
`scripts/verify-upstream-source-artifacts.py`:

1. Verifies every original source copy in the source tar against the candidate
   index, including the delivery manifest and checksum list.
   Required package/source pairs, engine inventories, component/file lists and
   target scopes must agree. Each pinned Debian descriptor's source identity
   and SHA-256/size entries must match all its original/patch companions; the
   descriptor parser does not claim a new signature verification.
2. Loads the exact three OCI digests through the existing loopback-only loader.
   It creates an individually labelled, non-running container for each digest;
   it never starts an image command. Docker provides the flattened rootfs.
3. Compares the installed Debian package/version/source/copyright and
   Built-Using inventories exactly, plus project/Go notices and engine binary
   and notice hashes. It also checks the chart's project notices.
4. Removes only the exact owned non-running containers and records the checked
   image digests, source index and source archive identities in
   `upstream-source-verification.json`.

The bundle manifest binds the receipt by hash. Promotion requires that receipt
and the same candidate inputs before registry authentication or artifact copy.
Image source labels and the existing SHA/tree/version/accepted-manifest and
protected evidence checks remain in force. The index intentionally does not
contain the final product image digest or its own Git revision: those identities
are produced after packaging, avoiding a circular source input.

Base packages can change during a later build, even with unchanged product Go
code. A package/source/notice difference therefore blocks packaging. Review the
actual new inventory, obtain the matching original public sources and published
checksums, update the index and re-run the checks. Do not remove a mismatch or
reuse an earlier receipt to make the bundle pass.

## Boundaries and checks

These are source-delivery and provenance checks, not a legal conclusion, release
approval, promise of all-purpose commercial permissions or an assertion that
every general-purpose compiler's sources must accompany Apache code. Applicable
upstream terms and the actual distribution model still govern the separate
payloads. Preserve engine terms and the notices in each component. Website
frontend and optional extension artifacts require their own applicable review.

```sh
python3 -B tests/licensing/test_upstream_sources.py
python3 -B tests/licensing/test_upstream_artifacts.py
```

Those offline tests cover corruption, unsafe paths, unauthorized URL/redirects,
bounded transfers, the empty Deb822-header regression, package/source drift,
notice and engine drift, receipt binding and exact-container cleanup ownership.
They do not replace inspecting the final bundle or verifying its actual public
source delivery through the normal release procedure.

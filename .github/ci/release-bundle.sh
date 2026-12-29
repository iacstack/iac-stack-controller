#!/usr/bin/env bash
set -euo pipefail

images=(controller runner-opentofu runner-terraform)
profile=$(python3 -B "$(dirname "${BASH_SOURCE[0]}")/../../scripts/release_profile.py" "$VERSION")
if [[ "$profile" == native ]]; then
  images+=(runner-ansible)
fi
targets=("${images[@]}" chart)
branch='test/release-homologation'
number='(0|[1-9][0-9]*)'
hex='^[a-f0-9]{40}$'
sha256='^[a-f0-9]{64}$'
die() { printf '%s\n' "$*" >&2; exit 1; }
hash() { sha256sum "$1" | cut -d' ' -f1; }
source_helper="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/release-source.py"
upstream_helper="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../scripts" && pwd)/verify-upstream-source-artifacts.py"

check_version() {
  [[ "${VERSION:-}" =~ ^v${number}\.${number}\.${number}(-(alpha|beta|rc)\.${number})?$ ]] ||
    die 'Use an exact SemVer release tag.'
}

check_run() {
  [[ "${EVIDENCE_RUN_ID:-}" =~ ^[0-9]+$ ]] || die 'Invalid evidence run ID.'
  gh api "repos/$GITHUB_REPOSITORY/actions/runs/$EVIDENCE_RUN_ID" |
    jq -er --arg repo "$GITHUB_REPOSITORY" --arg branch "$branch" --arg path "$1" '
      select(.event == "workflow_dispatch" and .conclusion == "success"
        and .head_branch == $branch and .head_repository.full_name == $repo
        and (.path | split("@")[0]) == $path) | .head_sha'
}

jobs_json() {
  gh api --paginate --slurp "repos/$GITHUB_REPOSITORY/actions/runs/$EVIDENCE_RUN_ID/jobs?per_page=100&filter=latest" |
    jq -c '[.[].jobs[]]'
}

verify_kind() {
  check_version
  local sha profile="${KIND_PROFILE:-full}"
  case "$profile" in
    full) ;;
    terraform-v040) [[ "$VERSION" == v0.4.0 ]] || die 'Terraform-only qualification is limited to v0.4.0.' ;;
    *) die 'Unknown Kind qualification profile.' ;;
  esac
  sha="$(check_run '.github/workflows/iacstack-kind-e2e.yml')"
  [[ "$sha" == "$GITHUB_SHA" ]] || die 'Kind evidence is not from this candidate SHA.'
  if [[ "$profile" == terraform-v040 ]]; then
    jobs_json | jq -e '
      ([ .[] | select(.name | startswith("Kind / ")) ] | map({name, conclusion}))
        == [{"name":"Kind / terraform / v0.4.0-operational-contract","conclusion":"success"}]
      and ([ .[] | select(.name == "Regression gate") | .conclusion ] == ["success"])
    ' >/dev/null || die 'Incomplete focused v0.4.0 Terraform Kind evidence.'
    return
  fi
  jobs_json | jq -e '
    [ .[] | select(.conclusion == "success") | .name ] as $passed |
    all(("tofu","terraform"); . as $engine |
      all(("governance","independent","lifecycle","recovery","active-execution","adoption");
          "Kind / \($engine) / \(.)" as $name | $passed | index($name) != null))' >/dev/null
}

layout_digest() {
  jq -er '.manifests | select(length == 1) | .[0].digest |
    select(test("^sha256:[a-f0-9]{64}$"))' "$1/index.json"
}

check_bundle() {
  local d name digest
  jq -e --arg version "$VERSION" --arg profile "$profile" '
    .version == $version and
    (.source_sha | test("^[a-f0-9]{40}$")) and
    (.source_tree | test("^[a-f0-9]{40}$")) and
    (.chart_archive_sha256 | test("^[a-f0-9]{64}$")) and
    (.digests | keys == (["chart","controller","runner-opentofu","runner-terraform"] +
      (if $profile == "native" then ["runner-ansible"] else [] end) | sort))' "$BUNDLE/manifest.json" >/dev/null
  [[ "$(hash "$BUNDLE/iacstack-controller-${VERSION#v}.tgz")" == \
    "$(jq -er .chart_archive_sha256 "$BUNDLE/manifest.json")" ]] || die 'Chart archive hash does not match.'
  for name in "${targets[@]}"; do
    d="$BUNDLE/$name"
    digest="$(jq -er --arg target "$name" '.digests[$target] | select(test("^sha256:[a-f0-9]{64}$"))' "$BUNDLE/manifest.json")"
    [[ "$(layout_digest "$d")" == "$digest" ]] || die "OCI index mismatch: $name"
    [[ "$(hash "$d/blobs/sha256/${digest#sha256:}")" == "${digest#sha256:}" ]] ||
      die "OCI manifest bytes do not match: $name"
  done
  if [[ "$profile" == native ]]; then
    bash "$(dirname "${BASH_SOURCE[0]}")/check-native-chart.sh" "$BUNDLE/iacstack-controller-${VERSION#v}.tgz" "$VERSION"
  fi
  # The .tgz given to the tester must be the exact layer that will be copied.
  digest="$(layout_digest "$BUNDLE/chart")"
  jq -e --arg digest "sha256:$(hash "$BUNDLE/iacstack-controller-${VERSION#v}.tgz")" '
    any(.layers[]; .mediaType == "application/vnd.cncf.helm.chart.content.v1.tar+gzip" and .digest == $digest)' \
      "$BUNDLE/chart/blobs/sha256/${digest#sha256:}" >/dev/null
  if [[ -f licensing/release-review.json ]] || jq -e 'has("source_archive")' "$BUNDLE/manifest.json" >/dev/null; then
    python3 "$source_helper" check --bundle "$BUNDLE" --manifest "$BUNDLE/manifest.json" >/dev/null
  fi
  if [[ "$profile" == native && "${1:-}" != assembling ]]; then
    jq -e 'has("upstream_sources")' "$BUNDLE/manifest.json" >/dev/null || die 'Missing native source receipt'
  fi
  if jq -e 'has("upstream_sources")' "$BUNDLE/manifest.json" >/dev/null; then
    python3 "$upstream_helper" check-record --bundle "$BUNDLE" >/dev/null
  fi

}

package_bundle() (
  check_version
  local registry port target chart item source_archive digests='{}'
  local product_sha="${IACSTACK_PRODUCT_SHA:-$GITHUB_SHA}"
  mkdir -p "$BUNDLE"
  [[ "$(git rev-parse HEAD)" == "$product_sha" ]]
  cmp config/crd/iacstack.yaml charts/iacstack-controller/crds/iacstack.yaml
  helm lint charts/iacstack-controller --strict
  helm package charts/iacstack-controller --version "${VERSION#v}" --app-version "$VERSION" --destination "$BUNDLE"
  chart="$BUNDLE/iacstack-controller-${VERSION#v}.tgz"
  source_archive=$(bash scripts/package-corresponding-source.sh "$BUNDLE" "$VERSION" | tail -n 1)
  python3 "$source_helper" create --bundle "$BUNDLE" --archive "$(basename "$source_archive")" \
    --revision "$product_sha" --tree "$(git rev-parse 'HEAD^{tree}')" --version "$VERSION" >/dev/null
  if [[ "$profile" == native ]]; then
    [[ -n "${IACSTACK_PRODUCT_SHA:-}" && -n "${IACSTACK_NATIVE:-}" ]] || die 'Private native producers required'
    GITHUB_SHA="$product_sha" python3 -B .github/ci/native-oci.py assemble "$IACSTACK_NATIVE" "$BUNDLE"
    for arch in amd64 arm64; do
      mkdir -p "$BUNDLE/native/$arch"
      for target in "${images[@]}"; do
        cp "$IACSTACK_NATIVE/$arch/$target-inventory.json" "$BUNDLE/native/$arch/"
      done
      cp "$IACSTACK_NATIVE/$arch/producer.json" "$BUNDLE/native/$arch/"
    done
  else
  docker buildx create --use
  for target in "${images[@]}"; do
    docker buildx build --platform linux/amd64 --target "$target" \
      --output "type=oci,dest=$BUNDLE/$target,tar=false" --sbom=true --provenance=mode=min \
      --label "org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" \
      --label "org.opencontainers.image.revision=$product_sha" \
      --label "org.opencontainers.image.version=$VERSION" .
  done
  fi
  registry="$(docker run --rm -d -p 127.0.0.1::5000 registry:2)"
  trap 'docker rm -f --volumes "$registry" >/dev/null 2>&1 || true' EXIT
  port="$(docker port "$registry" 5000/tcp | cut -d: -f2)"
  for _ in {1..20}; do
    curl -fsS --max-time 2 "http://127.0.0.1:$port/v2/" >/dev/null 2>&1 && break
    sleep 1
  done
  helm push "$chart" "oci://127.0.0.1:$port/charts" --plain-http
  oras cp --from-plain-http --to-oci-layout \
    "127.0.0.1:$port/charts/iacstack-controller:${VERSION#v}" "$BUNDLE/chart:${VERSION#v}"
  docker rm -f --volumes "$registry" >/dev/null
  trap - EXIT
  for target in "${targets[@]}"; do
    item="$(layout_digest "$BUNDLE/$target")"
    digests="$(jq -c --arg k "$target" --arg v "$item" '. + {($k):$v}' <<<"$digests")"
  done
  jq -n --arg version "$VERSION" --arg sha "$product_sha" \
    --arg tree "$(git rev-parse 'HEAD^{tree}')" --arg archive "$(hash "$chart")" \
    --arg kind "$EVIDENCE_RUN_ID" --argjson digests "$digests" \
    --arg source_archive "$(basename "$source_archive")" --arg source_hash "$(hash "$source_archive")" \
    --arg source_digest "$(jq -er .source_oci_digest "$BUNDLE/source-manifest.json")" \
    '{version:$version,source_sha:$sha,source_tree:$tree,kind_run_id:$kind,
      chart_archive_sha256:$archive,digests:$digests,source_archive:$source_archive,source_archive_sha256:$source_hash,source_oci_digest:$source_digest}' > "$BUNDLE/manifest.json"
  if [[ -n "${IACSTACK_PRODUCT_SHA:-}" ]]; then
    [[ "$GITHUB_WORKFLOW_SHA" =~ $hex && "$GITHUB_WORKFLOW_SHA" == "$GITHUB_SHA" ]] || die 'Workflow source identity differs.'
    jq --arg control "$GITHUB_WORKFLOW_SHA" '. + {control_plane_sha:$control}' "$BUNDLE/manifest.json" > "$BUNDLE/manifest.control.tmp"
    mv "$BUNDLE/manifest.control.tmp" "$BUNDLE/manifest.json"
  fi
  check_bundle assembling
  if [[ -f licensing/upstream-source-index.json ]]; then
    # Before the workflow can upload this bundle, inspect its actual images and
    # source copies. No product image is started; no public registry is written.
    local upstream
    upstream=$(python3 "$upstream_helper" verify --bundle "$BUNDLE")
    jq --argjson upstream "$upstream" '. + {upstream_sources:$upstream}' \
      "$BUNDLE/manifest.json" > "$BUNDLE/manifest.upstream.tmp"
    mv "$BUNDLE/manifest.upstream.tmp" "$BUNDLE/manifest.json"
    check_bundle
  fi
  printf 'Candidate manifest SHA-256: `%s`\n' "$(hash "$BUNDLE/manifest.json")" >> "$GITHUB_STEP_SUMMARY"
)

load_bundle() (
  check_version
  check_bundle
  local registry port target digest ref
  registry="$(docker run --rm -d -p 127.0.0.1::5000 registry:2)"
  trap 'docker rm -f --volumes "$registry" >/dev/null 2>&1 || true' EXIT
  port="$(docker port "$registry" 5000/tcp | cut -d: -f2)"
  for _ in {1..20}; do
    curl -fsS --max-time 2 "http://127.0.0.1:$port/v2/" >/dev/null 2>&1 && break
    sleep 1
  done
  for target in "${images[@]}"; do
    digest="$(layout_digest "$BUNDLE/$target")"
    ref="127.0.0.1:$port/iacstack-$target:$VERSION"
    oras cp --from-oci-layout --to-plain-http "$BUNDLE/$target@$digest" "$ref"
    [[ "$(oras manifest fetch --plain-http --descriptor "$ref" | jq -er .digest)" == "$digest" ]] ||
      die "Local registry digest mismatch: $target"
    if [[ "$profile" == native ]]; then
      case "$(uname -m):${ARCH:-}" in
        x86_64:amd64|aarch64:arm64) ;;
        *) die 'Native host required' ;;
      esac
      skopeo --override-arch "$ARCH" copy "oci:$BUNDLE/$target" "docker-daemon:iacstack-$target:$VERSION"
    else
      docker pull --platform linux/amd64 "$ref"
      docker tag "$ref" "iacstack-$target:$VERSION"
    fi
  done
)

target_ref() {
  if [[ "$1" == chart ]]; then
    printf 'ghcr.io/%s/charts/iacstack-controller:%s' "${GITHUB_REPOSITORY_OWNER,,}" "${VERSION#v}"
  else
    printf 'ghcr.io/%s/iacstack-%s:%s' "${GITHUB_REPOSITORY_OWNER,,}" "$1" "$VERSION"
  fi
}

promote_bundle() {
  check_version
  local sha source_tree target ref known want error_file source_delivery
  local -A skip=()
  [[ "$ACCEPTED_MANIFEST_SHA256" =~ $sha256 ]] || die 'Enter the accepted manifest SHA-256.'
  local evidence_prefix="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/"
  [[ "$ACCEPTANCE_URL" == "$evidence_prefix"* && ! "$ACCEPTANCE_URL" =~ [[:space:]] ]] ||
    die 'Enter the evidence URL in this GitHub repository.'
  sha="$(check_run '.github/workflows/release-candidate.yml')"
  [[ "$sha" =~ $hex ]]
  jobs_json | jq -e 'any(.[]; .name == "Package unpublished OCI bundle" and .conclusion == "success")' >/dev/null
  mkdir -p "$BUNDLE"
  gh run download "$EVIDENCE_RUN_ID" --repo "$GITHUB_REPOSITORY" --name release-candidate-bundle --dir "$BUNDLE"
  [[ "$(hash "$BUNDLE/manifest.json")" == "$ACCEPTED_MANIFEST_SHA256" ]] || die 'Accepted manifest SHA-256 does not match.'
  check_bundle
  if [[ -f licensing/upstream-source-index.json ]]; then
    # Absence is a failure too, including accepted older bundles without copies.
    python3 "$upstream_helper" check-record --bundle "$BUNDLE" >/dev/null
  fi
  [[ "$(jq -er .source_sha "$BUNDLE/manifest.json")" == "$sha" ]] || die 'Candidate provenance does not match.'
  source_tree="$(gh api "repos/$GITHUB_REPOSITORY/git/commits/$sha" --jq .tree.sha)"
  [[ "$source_tree" == "$(jq -er .source_tree "$BUNDLE/manifest.json")" &&
    "$source_tree" == "$(git rev-parse 'HEAD^{tree}')" ]] ||
    die 'main differs from the accepted candidate. Build and accept a new candidate.'
  grep -Fq "## $VERSION " CHANGELOG.md || die 'Add the version to CHANGELOG.md before packaging.'

  printf '%s' "$GH_TOKEN" | oras login ghcr.io --username "$GITHUB_ACTOR" --password-stdin
  error_file="$RUNNER_TEMP/release-registry-error"
  # Preflight every destination. On retry, accept an existing tag only if its
  # digest is already the intended one; never replace a different artifact.
  for target in "${targets[@]}"; do
    ref="$(target_ref "$target")"
    want="$(layout_digest "$BUNDLE/$target")"
    if known="$(oras manifest fetch --descriptor "$ref" 2>"$error_file")"; then
      [[ "$(jq -er .digest <<<"$known")" == "$want" ]] || die "Version tag already points to different content: $ref"
      skip["$target"]=1
    elif [[ ! "$(cat "$error_file")" =~ (MANIFEST_UNKNOWN|NAME_UNKNOWN|404[[:space:]]Not[[:space:]]Found|manifest[[:space:]]unknown|name[[:space:]]unknown|:[[:space:]]not[[:space:]]found) ]]; then
      cat "$error_file" >&2
      die "Could not verify whether $ref exists."
    fi
  done
  # Source delivery is a public artifact too. It must be approved, immutable by
  # digest, and anonymously readable before any non-source artifact is copied.
  source_delivery=null
  if [[ -f licensing/release-review.json ]] || jq -e 'has("source_archive")' "$BUNDLE/manifest.json" >/dev/null; then
    source_delivery=$(python3 "$source_helper" publish --bundle "$BUNDLE" \
      --manifest "$BUNDLE/manifest.json" --owner "${GITHUB_REPOSITORY_OWNER,,}")
  fi
  for target in "${targets[@]}"; do
    ref="$(target_ref "$target")"
    want="$(layout_digest "$BUNDLE/$target")"
    if [[ "${skip[$target]:-}" != 1 ]]; then
      oras cp --from-oci-layout "$BUNDLE/$target@$want" "$ref"
    fi
    [[ "$(oras manifest fetch --descriptor "$ref" | jq -er .digest)" == "$want" ]] ||
      die "Published digest mismatch: $ref"
  done
  jq --arg main "$GITHUB_SHA" --arg run "$EVIDENCE_RUN_ID" \
    --arg evidence "$ACCEPTANCE_URL" --arg hash "$ACCEPTED_MANIFEST_SHA256" --argjson source_delivery "$source_delivery" \
    '. + {main_sha:$main,candidate_run_id:$run,acceptance_url:$evidence,accepted_manifest_sha256:$hash,corresponding_source:$source_delivery}' \
      "$BUNDLE/manifest.json" > "$PROMOTION"
}

if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then return 0; fi

case "${1:-}" in
  verify-kind) verify_kind ;;
  package) package_bundle ;;
  check) check_version; check_bundle ;;
  load-local) load_bundle ;;
  promote) [[ "$profile" != native ]] || die 'Use the protected release cycle'; promote_bundle ;;
  *) die 'Usage: release-bundle.sh verify-kind|package|check|load-local|promote' ;;
esac

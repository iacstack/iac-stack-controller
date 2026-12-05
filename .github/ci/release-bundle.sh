#!/usr/bin/env bash
set -euo pipefail

targets=(controller runner-opentofu runner-terraform chart)
branch='test/release-homologation'
number='(0|[1-9][0-9]*)'
hex='^[a-f0-9]{40}$'
sha256='^[a-f0-9]{64}$'
die() { printf '%s\n' "$*" >&2; exit 1; }
hash() { sha256sum "$1" | cut -d' ' -f1; }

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
  local sha
  sha="$(check_run '.github/workflows/iacstack-kind-e2e.yml')"
  [[ "$sha" == "$GITHUB_SHA" ]] || die 'Kind evidence is not from this candidate SHA.'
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
  jq -e --arg version "$VERSION" '
    .version == $version and
    (.source_sha | test("^[a-f0-9]{40}$")) and
    (.source_tree | test("^[a-f0-9]{40}$")) and
    (.chart_archive_sha256 | test("^[a-f0-9]{64}$")) and
    (.digests | keys == ["chart","controller","runner-opentofu","runner-terraform"])' "$BUNDLE/manifest.json" >/dev/null
  [[ "$(hash "$BUNDLE/iacstack-controller-${VERSION#v}.tgz")" == \
    "$(jq -er .chart_archive_sha256 "$BUNDLE/manifest.json")" ]] || die 'Chart archive hash does not match.'
  for name in "${targets[@]}"; do
    d="$BUNDLE/$name"
    digest="$(jq -er --arg target "$name" '.digests[$target] | select(test("^sha256:[a-f0-9]{64}$"))' "$BUNDLE/manifest.json")"
    [[ "$(layout_digest "$d")" == "$digest" ]] || die "OCI index mismatch: $name"
    [[ "$(hash "$d/blobs/sha256/${digest#sha256:}")" == "${digest#sha256:}" ]] ||
      die "OCI manifest bytes do not match: $name"
  done
  # The .tgz given to the tester must be the exact layer that will be copied.
  digest="$(layout_digest "$BUNDLE/chart")"
  jq -e --arg digest "sha256:$(hash "$BUNDLE/iacstack-controller-${VERSION#v}.tgz")" '
    any(.layers[]; .mediaType == "application/vnd.cncf.helm.chart.content.v1.tar+gzip" and .digest == $digest)' \
      "$BUNDLE/chart/blobs/sha256/${digest#sha256:}" >/dev/null
}

package_bundle() (
  check_version
  local registry port target chart item digests='{}'
  mkdir -p "$BUNDLE"
  [[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]]
  cmp config/crd/iacstack.yaml charts/iacstack-controller/crds/iacstack.yaml
  helm lint charts/iacstack-controller --strict
  helm package charts/iacstack-controller --version "${VERSION#v}" --app-version "$VERSION" --destination "$BUNDLE"
  chart="$BUNDLE/iacstack-controller-${VERSION#v}.tgz"
  docker buildx create --use
  for target in controller runner-opentofu runner-terraform; do
    docker buildx build --platform linux/amd64 --target "$target" \
      --output "type=oci,dest=$BUNDLE/$target,tar=false" --sbom=true --provenance=mode=min \
      --label "org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" \
      --label "org.opencontainers.image.revision=$GITHUB_SHA" \
      --label "org.opencontainers.image.version=$VERSION" .
  done
  registry="$(docker run --rm -d -p 127.0.0.1::5000 registry:2)"
  trap 'docker rm -f "$registry" >/dev/null 2>&1 || true' EXIT
  port="$(docker port "$registry" 5000/tcp | cut -d: -f2)"
  for _ in {1..20}; do
    curl -fsS --max-time 2 "http://127.0.0.1:$port/v2/" >/dev/null 2>&1 && break
    sleep 1
  done
  helm push "$chart" "oci://127.0.0.1:$port/charts" --plain-http
  oras cp --from-plain-http --to-oci-layout \
    "127.0.0.1:$port/charts/iacstack-controller:${VERSION#v}" "$BUNDLE/chart:${VERSION#v}"
  docker rm -f "$registry" >/dev/null
  trap - EXIT
  for target in "${targets[@]}"; do
    item="$(layout_digest "$BUNDLE/$target")"
    digests="$(jq -c --arg k "$target" --arg v "$item" '. + {($k):$v}' <<<"$digests")"
  done
  jq -n --arg version "$VERSION" --arg sha "$GITHUB_SHA" \
    --arg tree "$(git rev-parse 'HEAD^{tree}')" --arg archive "$(hash "$chart")" \
    --arg kind "$EVIDENCE_RUN_ID" --argjson digests "$digests" \
    '{version:$version,source_sha:$sha,source_tree:$tree,kind_run_id:$kind,
      chart_archive_sha256:$archive,digests:$digests}' > "$BUNDLE/manifest.json"
  check_bundle
  printf 'Candidate manifest SHA-256: `%s`\n' "$(hash "$BUNDLE/manifest.json")" >> "$GITHUB_STEP_SUMMARY"
)

load_bundle() (
  check_version
  check_bundle
  local registry port target digest ref
  registry="$(docker run --rm -d -p 127.0.0.1::5000 registry:2)"
  trap 'docker rm -f "$registry" >/dev/null 2>&1 || true' EXIT
  port="$(docker port "$registry" 5000/tcp | cut -d: -f2)"
  for _ in {1..20}; do
    curl -fsS --max-time 2 "http://127.0.0.1:$port/v2/" >/dev/null 2>&1 && break
    sleep 1
  done
  for target in controller runner-opentofu runner-terraform; do
    digest="$(layout_digest "$BUNDLE/$target")"
    ref="127.0.0.1:$port/iacstack-$target:$VERSION"
    oras cp --from-oci-layout --to-plain-http "$BUNDLE/$target@$digest" "$ref"
    [[ "$(oras manifest fetch --plain-http --descriptor "$ref" | jq -er .digest)" == "$digest" ]] ||
      die "Local registry digest mismatch: $target"
    docker pull --platform linux/amd64 "$ref"
    docker tag "$ref" "iacstack-$target:$VERSION"
  done
)

target_ref() {
  local target="$1" path=''
  if [[ "${2:-official}" == preview ]]; then
    [[ "${PREVIEW_ID:-}" =~ ^rc\.[1-9][0-9]*$ ]] || die 'Use an explicit preview ID such as rc.1.'
    path="preview/${VERSION#v}/$PREVIEW_ID/"
  fi
  if [[ "$target" == chart ]]; then
    printf 'ghcr.io/%s/%scharts/iacstack-controller:%s' "${GITHUB_REPOSITORY_OWNER,,}" "$path" "${VERSION#v}"
  else
    printf 'ghcr.io/%s/%siacstack-%s:%s' "${GITHUB_REPOSITORY_OWNER,,}" "$path" "$target" "$VERSION"
  fi
}

load_reviewed_candidate() {
  local sha digest
  [[ "${ACCEPTED_MANIFEST_SHA256:-}" =~ $sha256 ]] || die 'Enter the reviewed manifest SHA-256.'
  sha="$(check_run '.github/workflows/release-candidate.yml')"
  [[ "$sha" =~ $hex ]]
  jobs_json | jq -e 'any(.[]; .name == "Package unpublished OCI bundle" and .conclusion == "success")' >/dev/null
  mkdir -p "$BUNDLE"
  gh run download "$EVIDENCE_RUN_ID" --repo "$GITHUB_REPOSITORY" --name release-candidate-bundle --dir "$BUNDLE"
  digest="$(hash "$BUNDLE/manifest.json")"
  [[ "$digest" == "$ACCEPTED_MANIFEST_SHA256" ]] || die 'Reviewed manifest SHA-256 does not match.'
  check_bundle
  [[ "$(jq -er .source_sha "$BUNDLE/manifest.json")" == "$sha" ]] || die 'Candidate provenance does not match.'
  candidate_tree="$(gh api "repos/$GITHUB_REPOSITORY/git/commits/$sha" --jq .tree.sha)"
  [[ "$candidate_tree" == "$(jq -er .source_tree "$BUNDLE/manifest.json")" ]] ||
    die 'The bundle does not match its original Git tree.'
}

copy_bundle() {
  local destination="$1" target ref known want error_file
  local -A skip=()
  error_file="$RUNNER_TEMP/release-registry-error"
  # Preflight every destination so a conflicting tag cannot start a partial publish.
  for target in "${targets[@]}"; do
    ref="$(target_ref "$target" "$destination")"
    want="$(layout_digest "$BUNDLE/$target")"
    if known="$(oras manifest fetch --descriptor "$ref" 2>"$error_file")"; then
      [[ "$(jq -er .digest <<<"$known")" == "$want" ]] || die "Version tag already points to different content: $ref"
      skip["$target"]=1
    elif [[ ! "$(cat "$error_file")" =~ (MANIFEST_UNKNOWN|NAME_UNKNOWN|404[[:space:]]Not[[:space:]]Found|manifest[[:space:]]unknown|name[[:space:]]unknown|:[[:space:]]not[[:space:]]found) ]]; then
      cat "$error_file" >&2
      die "Could not verify whether $ref exists."
    fi
  done
  for target in "${targets[@]}"; do
    ref="$(target_ref "$target" "$destination")"
    want="$(layout_digest "$BUNDLE/$target")"
    if [[ "${skip[$target]:-}" != 1 ]]; then
      oras cp --from-oci-layout "$BUNDLE/$target@$want" "$ref"
    fi
    [[ "$(oras manifest fetch --descriptor "$ref" | jq -er .digest)" == "$want" ]] ||
      die "Published digest mismatch: $ref"
  done
}

preview_bundle() {
  check_version
  [[ "${PREVIEW_ID:-}" =~ ^rc\.[1-9][0-9]*$ ]] || die 'Use an explicit preview ID such as rc.1.'
  load_reviewed_candidate
  printf '%s' "$GH_TOKEN" | oras login ghcr.io --username "$GITHUB_ACTOR" --password-stdin
  copy_bundle preview
  jq --arg run "$EVIDENCE_RUN_ID" --arg id "$PREVIEW_ID" --arg hash "$ACCEPTED_MANIFEST_SHA256" \
    '. + {candidate_run_id:$run,preview_id:$id,accepted_manifest_sha256:$hash}' \
    "$BUNDLE/manifest.json" > "$PREVIEW_RECEIPT"
  printf 'Preview only (acceptance pending): `%s`\n' "$(target_ref chart preview)" >> "$GITHUB_STEP_SUMMARY"
  printf 'Verify the preview packages allow anonymous pull before sharing.\n' >> "$GITHUB_STEP_SUMMARY"
}

verify_preview() {
  [[ "${PREVIEW_RUN_ID:-}" =~ ^[0-9]+$ ]] || die 'Enter a successful preview run ID.'
  local target ref want receipt anonymous
  gh api "repos/$GITHUB_REPOSITORY/actions/runs/$PREVIEW_RUN_ID" |
    jq -e --arg repo "$GITHUB_REPOSITORY" '
      select(.event == "workflow_dispatch" and .head_branch == "main" and .conclusion == "success"
        and .head_repository.full_name == $repo
        and (.path | split("@")[0]) == ".github/workflows/release-candidate.yml")' >/dev/null
  gh api --paginate --slurp "repos/$GITHUB_REPOSITORY/actions/runs/$PREVIEW_RUN_ID/jobs?per_page=100&filter=latest" |
    jq -e 'any(.[].jobs[]; .name == "Publish OCI preview to staging" and .conclusion == "success")' >/dev/null
  receipt="$RUNNER_TEMP/preview-evidence"
  mkdir -p "$receipt"
  gh run download "$PREVIEW_RUN_ID" --repo "$GITHUB_REPOSITORY" --name release-preview --dir "$receipt"
  jq -e --arg run "$EVIDENCE_RUN_ID" --arg hash "$ACCEPTED_MANIFEST_SHA256" --slurpfile bundle "$BUNDLE/manifest.json" '
    .candidate_run_id == $run and .accepted_manifest_sha256 == $hash and
    .source_sha == $bundle[0].source_sha and .version == $bundle[0].version and
    .digests == $bundle[0].digests' "$receipt/release-preview.json" >/dev/null
  PREVIEW_ID="$(jq -er .preview_id "$receipt/release-preview.json")"
  anonymous="$RUNNER_TEMP/preview-anonymous.json"
  printf '{"auths":{}}\n' > "$anonymous"
  for target in "${targets[@]}"; do
    ref="$(target_ref "$target" preview)"
    want="$(layout_digest "$BUNDLE/$target")"
    [[ "$(oras manifest fetch --registry-config "$anonymous" --descriptor "$ref" | jq -er .digest)" == "$want" ]] ||
      die "Public staging digest is unavailable or no longer matches acceptance: $ref"
  done
}

promote_bundle() {
  check_version
  local evidence_prefix="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/"
  [[ "$ACCEPTANCE_URL" == "$evidence_prefix"* && ! "$ACCEPTANCE_URL" =~ [[:space:]] ]] ||
    die 'Enter the evidence URL in this GitHub repository.'
  load_reviewed_candidate
  [[ "$candidate_tree" == "$(git rev-parse 'HEAD^{tree}')" ]] ||
    die 'main differs from the accepted candidate. Build and accept a new candidate.'
  grep -Fq "## $VERSION " CHANGELOG.md || die 'Add the version to CHANGELOG.md before packaging.'
  printf '%s' "$GH_TOKEN" | oras login ghcr.io --username "$GITHUB_ACTOR" --password-stdin
  verify_preview
  copy_bundle official
  jq --arg main "$GITHUB_SHA" --arg run "$EVIDENCE_RUN_ID" --arg preview "$PREVIEW_RUN_ID" \
    --arg evidence "$ACCEPTANCE_URL" --arg hash "$ACCEPTED_MANIFEST_SHA256" \
    '. + {main_sha:$main,candidate_run_id:$run,preview_run_id:$preview,acceptance_url:$evidence,accepted_manifest_sha256:$hash}' \
      "$BUNDLE/manifest.json" > "$PROMOTION"
}

case "${1:-}" in
  verify-kind) verify_kind ;;
  package) package_bundle ;;
  check) check_version; check_bundle ;;
  load-local) load_bundle ;;
  preview) preview_bundle ;;
  promote) promote_bundle ;;
  *) die 'Usage: release-bundle.sh verify-kind|package|check|load-local|preview|promote' ;;
esac

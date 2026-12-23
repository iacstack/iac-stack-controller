#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Publish only the reviewed artifact produced by this workflow's successful job.
set -euo pipefail
tools="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$tools/.github/ci/release-bundle.sh"
producer=$(python3 "$tools/.github/ci/release-one-run.py" verify-producer)
check_version
[[ "$VERSION" == v0.5.0 && "$ACCEPTED_MANIFEST_SHA256" =~ $sha256 ]]
[[ "$(hash "$BUNDLE/manifest.json")" == "$ACCEPTED_MANIFEST_SHA256" ]]
[[ "$(jq -er .source_sha "$BUNDLE/manifest.json")" == 441065d5efef9e6b9236f6c97954dec6258b4d0a ]]
[[ "$(jq -er .source_tree "$BUNDLE/manifest.json")" == 06bf0c333064b252bfa7a7a770dd098d4289749d ]]
[[ "$(jq -er .control_plane_sha "$BUNDLE/manifest.json")" == "$(jq -er .workflowSHA <<<"$producer")" ]]
check_bundle
review_args=()
if [[ "${IACSTACK_PROMOTION_MODE:-same-run}" == approved-producer ]]; then
  review_args=(--producer-run-id "$PRODUCER_RUN_ID" --producer-run-attempt "$PRODUCER_RUN_ATTEMPT")
fi
python3 "$tools/scripts/check-license.py" --release \
  --artifact-review "$BUNDLE/artifact-review.json" --bundle "$BUNDLE" "${review_args[@]}"

# Re-read the already approved source anonymously, before registry login/copy.
source_delivery=$(python3 "$source_helper" verify --manifest "$BUNDLE/manifest.json" \
  --owner "${GITHUB_REPOSITORY_OWNER,,}")
export ORAS_REGISTRY_CONFIG="$RUNNER_TEMP/verified-publish-oras.json"
printf '{"auths":{}}\n' > "$ORAS_REGISTRY_CONFIG"
trap 'rm -f -- "$ORAS_REGISTRY_CONFIG"' EXIT
printf '%s' "$GH_TOKEN" | oras login --registry-config "$ORAS_REGISTRY_CONFIG" ghcr.io \
  --username "$GITHUB_ACTOR" --password-stdin
error_file="$RUNNER_TEMP/verified-publish-error"
declare -A skip=()
for target in "${targets[@]}"; do
  ref="$(target_ref "$target")"
  want="$(layout_digest "$BUNDLE/$target")"
  if known="$(oras manifest fetch --registry-config "$ORAS_REGISTRY_CONFIG" --descriptor "$ref" 2>"$error_file")"; then
    [[ "$(jq -er .digest <<<"$known")" == "$want" ]] || die 'Published tag collides with different content.'
    skip["$target"]=1
  elif [[ ! "$(cat "$error_file")" =~ (MANIFEST_UNKNOWN|NAME_UNKNOWN|404[[:space:]]Not[[:space:]]Found|manifest[[:space:]]unknown|name[[:space:]]unknown|:[[:space:]]not[[:space:]]found) ]]; then
    die 'Registry destination state is unknown.'
  fi
done
for target in "${targets[@]}"; do
  ref="$(target_ref "$target")"
  want="$(layout_digest "$BUNDLE/$target")"
  if [[ "${skip[$target]:-}" != 1 ]]; then
    oras cp --to-registry-config "$ORAS_REGISTRY_CONFIG" --from-oci-layout "$BUNDLE/$target@$want" "$ref"
  fi
  [[ "$(oras manifest fetch --registry-config "$ORAS_REGISTRY_CONFIG" --descriptor "$ref" | jq -er .digest)" == "$want" ]]
done
jq --arg main "$GITHUB_WORKFLOW_SHA" --arg run "$GITHUB_RUN_ID" \
  --arg attempt "$GITHUB_RUN_ATTEMPT" --argjson producer "$producer" --arg evidence "$ACCEPTANCE_URL" \
  --arg hash "$ACCEPTED_MANIFEST_SHA256" --argjson source_delivery "$source_delivery" \
  '. + {publication_profile:"verified-one-run",main_sha:$main,
    candidate_run_id:$producer.runID,run_attempt:$producer.runAttempt,producer_job:"verified_package",
    promotion_workflow_sha:$main,promotion_run_id:$run,promotion_run_attempt:$attempt,
    acceptance_url:$evidence,accepted_manifest_sha256:$hash,corresponding_source:$source_delivery}' \
  "$BUNDLE/manifest.json" > "$PROMOTION"
rm -- "$ORAS_REGISTRY_CONFIG"

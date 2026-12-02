set -euo pipefail
umask 077
intent="$(iacstack intent read)"
repository="$(jq -er '.intent.sourceRef.repository' <<<"$intent")"
module="$(jq -er '.intent.sourceRef.path' <<<"$intent")"
version="$(jq -er '.intent.sourceRef.version' <<<"$intent")"
stack="$(jq -er '.intent.stack' <<<"$intent")"
operation="$(jq -er '.intent.operation' <<<"$intent")"
intent_hash="$(jq -er '.intentHash' <<<"$intent")"
case "$stack" in
  opa-s3-public|opa-s3-private)
    scenario=s3
    [[ "$repository" == https://github.com/terraform-aws-modules/terraform-aws-s3-bucket.git && "$version" == v4.1.2 ]]
    export TF_VAR_bucket_name="iacstack-${stack}-${LAB_EXPECTED_ACCOUNT}-${LAB_S3_SUFFIX}"
    export TF_VAR_public_requested=false
    if [[ "$stack" == opa-s3-public ]]; then export TF_VAR_public_requested=true; fi
    ;;
  opa-vpc)
    scenario=vpc
    [[ "$repository" == https://github.com/terraform-aws-modules/terraform-aws-vpc.git && "$version" == v5.19.0 ]]
    ;;
  *) exit 2 ;;
esac
export TF_VAR_account_id=${LAB_EXPECTED_ACCOUNT} TF_VAR_region="$LAB_AWS_REGION"
[[ "$module" == "examples/complete" ]]
[[ "$operation" == apply || "$operation" == destroy ]]
binding="s3://${LAB_BUCKET}/states/$stack/terraform.tfstate"
existing="$(jq -r '.binding // empty' <<<"$intent")"
[[ -z "$existing" || "$existing" == "$binding" ]]
pinned="$(jq -r '.pinnedReference // empty' <<<"$intent")"
plan_args=()
if [[ "$operation" == destroy ]]; then plan_args+=(-destroy); fi
token() {
  printf '%s\n' "$(sha256sum /workspace/change.plan | cut -d ' ' -f1)" "$revision" "$binding" "$intent_hash" "$IAC_ENGINE" | sha256sum | cut -d ' ' -f1
}
if [[ -n "$pinned" ]]; then
  [[ "$pinned" =~ ^[0-9a-f]{40}$ ]]
  ref="$pinned"
else
  ref="refs/tags/$version"
  git check-ref-format "$ref"
fi
git init -q /workspace/source
git -C /workspace/source fetch -q --depth=1 "$repository" "$ref"
git -C /workspace/source checkout -q --detach FETCH_HEAD
revision="$(git -C /workspace/source rev-parse HEAD)"
iacstack resolve --reference "$revision" --binding "$binding"
mkdir -p /workspace/source/.iacstack-root
cd /workspace/source/.iacstack-root
cp "/sg-root/$scenario.tf" main.tf
"$IAC_ENGINE" init -input=false -backend-config=bucket=${LAB_BUCKET} "-backend-config=key=states/$stack/terraform.tfstate" "-backend-config=region=$LAB_AWS_REGION" -backend-config=encrypt=true -backend-config=use_lockfile=true
printf '\n\033[1;36m=== Terraform validate ===\033[0m\n'
"$IAC_ENGINE" validate
printf '\n\033[1;36m=== Terraform plan | stack: %s | operation: %s ===\033[0m\n' "$stack" "$operation"
status=0
"$IAC_ENGINE" plan -input=false -detailed-exitcode -out=/workspace/change.plan "${plan_args[@]}" || status=$?
case "$status" in
  0) printf '\n\033[1;32m=== Plan concluído: sem alterações ===\033[0m\n' ;;
  2) printf '\n\033[1;33m=== Plan concluído: alterações propostas ===\033[0m\n' ;;
  *) printf '\n\033[1;31m=== Plan falhou (exit %s) ===\033[0m\n' "$status" >&2; exit "$status" ;;
esac
printf '%s' none > /tmp/vpc-id
if [[ "$scenario" == vpc ]]; then
  if id="$("$IAC_ENGINE" output -raw vpc_id 2>/dev/null)" && [[ "$id" =~ ^vpc-[0-9a-f]+$ ]]; then
    printf '%s' "$id" > /tmp/vpc-id
  fi
fi
"$IAC_ENGINE" show -json /workspace/change.plan |
  jq --arg scenario "$scenario" --arg operation "$operation" '{scenario:$scenario,operation:$operation,plan:{resource_changes:.resource_changes,resource_drift:(.resource_drift // [])},external_flow_logs:[]}' > /workspace/policy-input.json
jq -r '(.plan.resource_drift | length) > 0' /workspace/policy-input.json > /tmp/drift
MODE=plan
STACK=$stack
OPERATION=$operation
REVISION=$revision
VERSION=$("$IAC_ENGINE" version -json | jq -er .terraform_version)
FINGERPRINT=$(sha256sum /workspace/change.plan | cut -d ' ' -f1)
for key in stack operation revision version fingerprint; do
  env_key=${key^^}
  printf '%s' "${!env_key}" > "/tmp/$key"
done
"$IAC_ENGINE" show -json /workspace/change.plan | bash /review/render-report.sh --arg mode "$MODE" --arg stack "$STACK" --arg environment "$ENVIRONMENT" --arg engine "$ENGINE_LABEL" \
  --arg version "$VERSION" --arg operation "$OPERATION" --arg execution "$WORKFLOW_UID" --arg revision "$REVISION" \
  --arg workflow "$WORKFLOW" --arg generated "$(date -u +%FT%TZ)" --arg fingerprint "$FINGERPRINT" \
  --arg policy_revision "${POLICY_REVISION:-}" > /tmp/plan-review.html
token > /tmp/plan-token
rm -rf .terraform

set -euo pipefail
umask 077
intent="$(iacstack intent read)"
repository="$(jq -er '.intent.sourceRef.repository' <<<"$intent")"
module="$(jq -er '.intent.sourceRef.path' <<<"$intent")"
version="$(jq -er '.intent.sourceRef.version' <<<"$intent")"
stack="$(jq -er '.intent.stack' <<<"$intent")"
operation="$(jq -er '.intent.operation' <<<"$intent")"
intent_hash="$(jq -er '.intentHash' <<<"$intent")"
[[ "$repository" == https://github.com/terraform-aws-modules/terraform-aws-security-group.git ]]
[[ "$module" == "examples/complete" ]]
[[ "$stack" == manual-approval-security-group ]]
[[ "$operation" == apply || "$operation" == destroy ]]
[[ "$IAC_ENGINE" == tofu || "$IAC_ENGINE" == terraform ]]
binding="s3://${LAB_BUCKET}/states/$stack/terraform.tfstate"
existing="$(jq -r '.binding // empty' <<<"$intent")"
[[ -z "$existing" || "$existing" == "$binding" ]]
pinned="$(jq -r '.pinnedReference // empty' <<<"$intent")"
vpc_id="$(jq -er '.intent.inputs.vpc_id | strings | select(length > 0)' <<<"$intent")"
if [[ "$vpc_id" != "${LAB_EXPECTED_VPC}" ]]; then
  printf '%s\n' 'spec.inputs.vpc_id must match the sandbox VPC configured for this workflow.' >&2
  exit 1
fi
export TF_VAR_account_id=${LAB_EXPECTED_ACCOUNT} TF_VAR_region="$LAB_AWS_REGION" TF_VAR_vpc_id="$vpc_id"
plan_args=()
if [[ "$operation" == destroy ]]; then plan_args+=(-destroy); fi
token() {
  printf '%s\n' "$(sha256sum /workspace/change.plan | cut -d ' ' -f1)" "$revision" "$binding" "$intent_hash" "$IAC_ENGINE" | sha256sum | cut -d ' ' -f1
}
cp -R /tmp/validated-source /workspace/source
revision="$(git -C /workspace/source rev-parse HEAD)"
[[ -z "$pinned" || "$revision" == "$pinned" ]]
iacstack resolve --reference "$revision" --binding "$binding"
cd /workspace/source/.iacstack-root
"$IAC_ENGINE" init -input=false -backend-config=bucket=${LAB_BUCKET} "-backend-config=key=states/$stack/terraform.tfstate" "-backend-config=region=$LAB_AWS_REGION" -backend-config=encrypt=true -backend-config=use_lockfile=true
status=0
"$IAC_ENGINE" plan -input=false -detailed-exitcode -out=/workspace/change.plan "${plan_args[@]}" || status=$?
case "$status" in
  0) printf '\n\033[1;32m=== Plan concluído: sem alterações ===\033[0m\n' ;;
  2) printf '\n\033[1;33m=== Plan concluído: alterações propostas ===\033[0m\n' ;;
  *) printf '\n\033[1;31m=== Plan falhou (exit %s) ===\033[0m\n' "$status" >&2; exit "$status" ;;
esac
MODE=plan
STACK=$stack
OPERATION=$operation
REVISION=$revision
VERSION=$("$IAC_ENGINE" version -json | jq -er .terraform_version)
FINGERPRINT=$(sha256sum /workspace/change.plan | cut -d ' ' -f1)
printf '%s\n' "$stack" > /tmp/stack
printf '%s\n' "$FINGERPRINT" > /tmp/fingerprint
"$IAC_ENGINE" show -json /workspace/change.plan | bash /review/render-report.sh --arg mode "$MODE" --arg stack "$STACK" --arg environment "$ENVIRONMENT" --arg engine "$ENGINE_LABEL" \
  --arg version "$VERSION" --arg operation "$OPERATION" --arg execution "$WORKFLOW_UID" --arg revision "$REVISION" \
  --arg workflow "$WORKFLOW" --arg generated "$(date -u +%FT%TZ)" --arg fingerprint "$FINGERPRINT" \
  --arg policy_revision "${POLICY_REVISION:-}" > /tmp/plan-review.html
token > /tmp/plan-token
rm -rf .terraform
: > /tmp/execution-state
: > /tmp/execution-result
printf '%s\n' none > /tmp/plan-action
if [[ "$status" == 0 && "$operation" == apply ]]; then
  iacstack result --outcome NoChanges
else
  iacstack progress --phase Waiting --reason ManualApproval
  printf '%s\n' apply > /tmp/plan-action
fi

set -euo pipefail
umask 077
cp -R /tmp/s3-workspace/. /workspace/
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
mkdir -p /workspace/source/.iacstack-root
cd /workspace/source/.iacstack-root
revision="$(git -C /workspace/source rev-parse HEAD)"
[[ -z "$pinned" || "$revision" == "$pinned" ]]
[[ "$(token)" == "$TOKEN" ]]
"$IAC_ENGINE" init -input=false -backend-config=bucket=${LAB_BUCKET} "-backend-config=key=states/$stack/terraform.tfstate" "-backend-config=region=$LAB_AWS_REGION" -backend-config=encrypt=true -backend-config=use_lockfile=true
iacstack authorization claim --token "$TOKEN" --timeout 30s
"$IAC_ENGINE" apply -input=false /workspace/change.plan
"$IAC_ENGINE" plan -input=false -detailed-exitcode "${plan_args[@]}"
iacstack result --outcome Verified

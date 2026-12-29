set -euo pipefail
umask 077
intent="$(iacstack intent read)"
repository="$(jq -er '.intent.sourceRef.repository' <<<"$intent")"
module="$(jq -er '.intent.sourceRef.path' <<<"$intent")"
version="$(jq -er '.intent.sourceRef.version' <<<"$intent")"
stack="$(jq -er '.intent.stack' <<<"$intent")"
operation="$(jq -er '.intent.operation' <<<"$intent")"
intent_hash="$(jq -er '.intentHash' <<<"$intent")"
[[ "$repository" == https://github.com/iacstack/iac-stack-controller.git ]]
[[ "$module" == website/static/examples/quickstart/module ]]
# One isolated lab namespace. Keep each state key distinct.
[[ "$stack" =~ ^[a-z0-9][-a-z0-9.]{0,61}[a-z0-9]$ || "$stack" =~ ^[a-z0-9]$ ]]
[[ "$(jq -er '.intent.namespace' <<<"$intent")" == "$STACK_NAMESPACE" ]]
[[ "$operation" == apply || "$operation" == destroy ]]
[[ "$IAC_ENGINE" == tofu || "$IAC_ENGINE" == terraform ]]
binding="kind:iacstack-quickstart/$stack"
existing="$(jq -r '.binding // empty' <<<"$intent")"
[[ -z "$existing" || "$existing" == "$binding" ]]
pinned="$(jq -r '.pinnedReference // empty' <<<"$intent")"
export TF_VAR_stack_name="$stack"
export TF_VAR_message="$(jq -er '.intent.inputs.message' <<<"$intent")"
plan_args=()
if [[ "$operation" == destroy ]]; then plan_args+=(-destroy); fi
token() {
  printf '%s\n' "$(sha256sum /workspace/change.plan | cut -d ' ' -f1)" "$revision" "$binding" "$intent_hash" "$IAC_ENGINE" | sha256sum | cut -d ' ' -f1
}
if [[ -n "$pinned" ]]; then
  [[ "$pinned" =~ ^[0-9a-f]{40}$ ]]
  ref="$pinned"
else
  ref="refs/heads/$version"
  git check-ref-format "$ref"
fi
git init -q /workspace/source
git -C /workspace/source fetch -q --depth=1 "$repository" "$ref"
git -C /workspace/source checkout -q --detach FETCH_HEAD
revision="$(git -C /workspace/source rev-parse HEAD)"
iacstack resolve --reference "$revision" --binding "$binding"
cd "/workspace/source/$module"
"$IAC_ENGINE" init -input=false "-backend-config=secret_suffix=$stack"
"$IAC_ENGINE" validate
status=0
"$IAC_ENGINE" plan -input=false -detailed-exitcode -out=/workspace/change.plan "${plan_args[@]}" || status=$?
[[ "$status" == 0 || "$status" == 2 ]]
mode="$(jq -er '.intent.inputs.policy_mode' <<<"$intent")"
deletes="$("$IAC_ENGINE" show -json /workspace/change.plan | jq '[.resource_changes[]? | select(.change.actions | index("delete"))] | length')"
jq -n --arg mode "$mode" --arg operation "$operation" --argjson changes "$status" --argjson deletes "$deletes" '{mode:$mode,operation:$operation,plan_exit:$changes,deletes:$deletes}' > /workspace/policy-input.json
token > /tmp/plan-token

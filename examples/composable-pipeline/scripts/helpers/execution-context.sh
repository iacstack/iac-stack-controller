# Loads execution inputs, validates the target and identifies the saved plan.
# Shared intent validation, workspace paths, and the saved-plan identity.
intent="$(iacstack intent read)"
stack="$(jq -er '.intent.stack' <<<"$intent")"
operation="$(jq -er '.intent.operation' <<<"$intent")"
intent_hash="$(jq -er '.intentHash' <<<"$intent")"
repository="$(jq -er '.intent.sourceRef.repository' <<<"$intent")"
module="$(jq -er '.intent.sourceRef.path' <<<"$intent")"
reference="$(jq -er '.pinnedReference // .intent.sourceRef.version' <<<"$intent")"
# This lab deliberately allowlists the source and uses the existing isolated Kind namespace.
[[ "$repository" == https://github.com/iacstack/iac-stack-controller.git ]]
[[ "$module" == website/static/examples/quickstart/module ]]
[[ "$reference" =~ ^[0-9a-f]{40}$ ]]
[[ "$stack" =~ ^compose-[a-z][a-z0-9-]{0,29}$ ]]
[[ "$operation" == apply || "$operation" == destroy ]]
[[ "$IAC_ENGINE" == tofu || "$IAC_ENGINE" == terraform ]]
source "$(dirname -- "${BASH_SOURCE[0]}")/backend.sh"
source_dir=/workspace/source
configure_backend
existing="$(jq -r '.binding // empty' <<<"$intent")"
if [[ -n "$existing" && "$binding" != "$existing" ]]; then
  echo "State binding differs from the existing stack; automatic migration is not supported" >&2
  exit 2
fi
# Set the module inputs and paths shared by the stages.
export TF_VAR_stack_name="$stack"
export TF_VAR_message="$(jq -er '.intent.inputs.message' <<<"$intent")"
plan=/workspace/change.plan
plan_args=()
if [[ "$operation" == destroy ]]; then plan_args+=(-destroy); fi

# Bind review and authorization to the exact plan, source, target and engine.
plan_token() {
  {
    printf '%s\n' "$(sha256sum "$plan" | cut -d ' ' -f1)" "$reference" "$binding" "$intent_hash" "$IAC_ENGINE"
    if [[ -n "${TEKTON_RUN_UID:-}" ]]; then printf '%s\n' "$TEKTON_RUN_UID"; fi
  } | sha256sum | cut -d ' ' -f1
}

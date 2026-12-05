# Selects Kubernetes or S3 state, then prepares and initializes the module.
# Backend selection is owned by the workflow, not by stack inputs.
configure_backend() {
  case "${IACSTACK_BACKEND:-kubernetes}" in
    kubernetes)
      binding="kind:iacstack-quickstart/$stack"
      work_module_dir="$source_dir/$module"
      ;;
    s3)
      local bucket="${IACSTACK_S3_BUCKET:-}" region="${IACSTACK_S3_REGION:-}" prefix="${IACSTACK_S3_PREFIX:-}"
      local segment='[A-Za-z0-9][A-Za-z0-9._-]{0,62}'
      [[ "$bucket" =~ ^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$ ]]
      [[ "$region" =~ ^[a-z]{2}(-[a-z0-9]+)+-[0-9]+$ && "${#region}" -le 32 ]]
      [[ "$prefix" =~ ^$segment(/$segment)*$ && "${#prefix}" -le 180 ]]
      state_key="$prefix/$stack/terraform.tfstate"
      # Keep the identity within the controller's opaque-value contract.
      # Hash only the exact key; region and bucket stay visible for diagnosis.
      local key_digest
      key_digest="$(printf '%s' "$state_key" | sha256sum | cut -d ' ' -f1)"
      binding="s3:$region:$bucket:$key_digest"
      # Work in a disposable copy so the pinned checkout stays untouched.
      work_module_dir=/workspace/s3-module
      ;;
    *) echo "Unsupported workflow state backend" >&2; return 2 ;;
  esac
}

prepare_module() {
  if [[ "${IACSTACK_BACKEND:-kubernetes}" == s3 ]]; then
    local override=zz_iacstack_backend_override.tf
    [[ ! -e "$source_dir/$module/$override" && ! -L "$source_dir/$module/$override" ]]
    mkdir -p "$work_module_dir"
    cp -R "$source_dir/$module/." "$work_module_dir/"
    cat > "$work_module_dir/$override" <<'HCL'
terraform {
  backend "s3" {}
}
HCL
  fi
}

init_backend() {
  if [[ "${IACSTACK_BACKEND:-kubernetes}" == s3 ]]; then
    # Use the runner's AWS SDK identity. Never write credentials into the plan or config.
    "$IAC_ENGINE" init -input=false \
      "-backend-config=bucket=$IACSTACK_S3_BUCKET" \
      "-backend-config=region=$IACSTACK_S3_REGION" \
      "-backend-config=key=$state_key" \
      "-backend-config=encrypt=true" \
      "-backend-config=use_lockfile=true"
  else
    "$IAC_ENGINE" init -input=false "-backend-config=secret_suffix=$stack"
  fi
}

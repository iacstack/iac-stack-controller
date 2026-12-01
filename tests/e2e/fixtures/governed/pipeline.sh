#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${WORKFLOW:?}"
intent="$(iacstack intent read)"
value() { jq -er "$1" <<<"$intent"; }
bound() { jq -er "$1" <<<"$EXECUTION_CONTEXT"; }
digest() { sha256sum "$1" | cut -d ' ' -f 1; }
policy_digest() { (cd /platform/policy && LC_ALL=C sha256sum *.rego *.yaml) | sha256sum | cut -d ' ' -f 1; }

block() {
  iacstack result --outcome Blocked --reason "$1" --message "$2"
  printf '%s\n' false > /tmp/allowed
}

configure_aws_profiles() {
  local destination="$1" account backend_account role source
  account="$(jq -er .target.accountId <<<"$destination")"
  backend_account="$(jq -er .backendAccount <<<"$destination")"
  role="$(jq -er .target.roleArn <<<"$destination")"
  export AWS_CONFIG_FILE=/tmp/iacstack-aws-config
  : > "$AWS_CONFIG_FILE"
  source=credential_source=EcsContainer
  if [[ "$account" != "$backend_account" ]]; then
    printf '[profile iacstack-client]\nrole_arn = arn:aws:iam::%s:role/TerraformClient\ncredential_source = EcsContainer\nduration_seconds = 3600\n\n' \
      "$account" >> "$AWS_CONFIG_FILE"
    source=source_profile=iacstack-client
  fi
  printf '[profile iacstack-execution]\nrole_arn = %s\n%s\nduration_seconds = 3600\n' \
    "$role" "$source" >> "$AWS_CONFIG_FILE"
}

resolve() {
  local profile=/platform/profile/simulator.json slot repository path reference revision binding resolved
  : > /tmp/execution-result
  : > /tmp/execution-context
  slot="$(value .intent.stack)"
  local aws_stack=""
  if jq -e --arg slot "$slot" '.stacks | has($slot)' /platform/profile/aws-spoke.json >/dev/null; then
    jq -e --arg slot "$slot" 'del(.stacks) + .stacks[$slot] + {slots:[$slot]}' \
      /platform/profile/aws-spoke.json > /tmp/aws-profile.json
    profile=/tmp/aws-profile.json
    aws_stack="$(jq -er .stack "$profile")"
  fi
  repository="$(value .intent.sourceRef.repository)"
  path="$(value .intent.sourceRef.path)"
  if ! jq -e --arg repo "$repository" --arg path "$path" \
      '.repository == $repo and .path == $path' "$profile" >/dev/null; then
    block SourceNotAllowed 'O repositório ou caminho não está autorizado pelo perfil.'
    return
  fi
  if ! jq -e --arg slot "$slot" --argjson intent "$(value .intent)" \
      '.context == $intent.inputs and .stackNamespace == $intent.namespace and (.slots | index($slot) != null)' \
      "$profile" >/dev/null; then
    block ContextNotAllowed 'O contexto e a identidade da stack não estão autorizados pelo perfil.'
    return
  fi
  local target account
  account="$(aws sts get-caller-identity --region "$(jq -er .region /platform/platform/platform.json)" --query Account --output text)"
  [[ "$account" == "$(jq -er .accountId /platform/platform/platform.json)" ]] || { block BackendIdentityMismatch 'Identidade AWS não corresponde à conta da plataforma.'; return; }
  if [[ -n "$aws_stack" ]]; then
    local entity environment
    entity="$(jq -er .context.entity "$profile")"
    environment="$(jq -er .context.environment "$profile")"
    target="$(python3 /platform/scripts/resolve-target.py /platform/common/common.yaml /platform/platform/platform.json "$entity" "$environment" "$aws_stack")"
    configure_aws_profiles "$target"
    local assumed expected_arn
    expected_arn="arn:aws:sts::$(jq -er .target.accountId <<<"$target"):assumed-role/$(jq -er '.target.roleArn | split("/")[-1]' <<<"$target")/"
    if ! assumed="$(aws sts get-caller-identity --profile iacstack-execution --region "$(jq -er .target.region <<<"$target")" --query Arn --output text)" || [[ "$assumed" != "$expected_arn"* ]]; then
      block TargetIdentityMismatch 'Não foi possível assumir a role de execução pelo caminho autorizado.'
      return
    fi
    resolved="$(jq -ceS --argjson target "$target" '
      {repository, path, configurationPath, backend:$target.backend, backendAccount:$target.backendAccount,
       policyProfile, iac, context, stackNamespace, target:$target.target,
       variables:{entity:.context.entity, environment:.context.environment, region:$target.target.region,
                  account_id:$target.target.accountId, execution_role_arn:$target.target.roleArn}}' "$profile")"
  else
    target="$(python3 /platform/scripts/resolve-target.py /platform/common/common.yaml /platform/platform/platform.json simulator "$slot")"
    resolved="$(jq -ceS --arg slot "$slot" --argjson target "$target" '
      {repository, path, configurationPath, backend:$target.backend, backendAccount:$target.backendAccount, policyProfile, iac, context,
       stackNamespace, target:.context,
       variables:{slot:$slot, namespace:.resourceNamespace}}' "$profile")"
  fi
  binding="$(printf '%s' "$resolved" | sha256sum | cut -d ' ' -f 1)"
  if [[ -n "$(value '.binding // ""')" && "$(value .binding)" != "$binding" ]]; then
    block BindingChanged 'O perfil efetivo diverge do vínculo registrado para a stack.'
    return
  fi
  reference="$(value '.pinnedReference // .intent.sourceRef.version')"
  if [[ "$reference" == latest ]]; then
    reference=HEAD
    if [[ "$repository" == "$(jq -er .gitOpsRepository "$profile")" ]]; then
      local annotation
      annotation="$(value .intent.revisionAnnotation)"
      if [[ -n "$annotation" && ! "$annotation" =~ ^[a-f0-9]{40}$ ]]; then
        block InvalidGitOpsRevision 'A revisão GitOps deve ser um commit Git completo.'
        return
      fi
      reference=${annotation:-HEAD}
    fi
  fi
  if [[ ! "$reference" =~ ^[a-zA-Z0-9][a-zA-Z0-9._/-]*$ ]] || ! git check-ref-format --allow-onelevel "$reference"; then
    block InvalidReference 'A referência Git tem formato inválido.'
    return
  fi
  git init -q /tmp/source
  git -C /tmp/source fetch -q --depth=1 -- "$repository" "$reference"
  revision="$(git -C /tmp/source rev-parse 'FETCH_HEAD^{commit}')"
  [[ "$revision" =~ ^[a-f0-9]{40}$ ]]
  if [[ "$reference" =~ ^[a-f0-9]{40}$ && "$revision" != "$reference" ]]; then
    block ReferenceChanged 'O commit encontrado diverge da revisão solicitada.'
    return
  fi
  jq -c --arg revision "$revision" --arg binding "$binding" \
    '. + {revision:$revision, binding:$binding}' <<<"$resolved" > /tmp/execution-context
  printf '%s\n' true > /tmp/allowed
}

if [[ "$1" == resolve ]]; then
  resolve
  exit 0
fi

workspace="/state/$WORKFLOW"
root="$workspace/source/$(bound .path)"
operation="$(value .intent.operation)"
intent_hash="$(value .intentHash)"
saved="$workspace/plan.bin"
IAC_BIN="$(bound .iac)"
case "$IAC_BIN" in terraform|tofu) ;; *) exit 2 ;; esac
export IAC_BIN
TF_DATA_DIR="$(mktemp -d /tmp/iacstack-tf-data.XXXXXX)"
export TF_DATA_DIR TF_WORKSPACE=default
# O workspace do plano fica em /state. Os providers locais podem ser liberados ao sair do Pod.
trap 'rm -rf -- "$TF_DATA_DIR"' EXIT
export AWS_REGION="$(bound .backend.region)"
export AWS_DEFAULT_REGION="$AWS_REGION"
if [[ "$(bound '.target.type // ""')" == aws ]]; then
  configure_aws_profiles "$EXECUTION_CONTEXT"
  export TF_VAR_execution_profile=iacstack-execution
fi
# Cada Pod tem filesystem efêmero; artifacts restauram o mesmo caminho absoluto.

checkout() {
  local destination="$1" revision="$2"
  git init -q "$destination"
  git -C "$destination" fetch -q --depth=1 -- "$(bound .repository)" "$revision"
  git -C "$destination" checkout -q --detach FETCH_HEAD
  [[ "$(git -C "$destination" rev-parse HEAD)" == "$revision" ]]
}

bind_state() {
  local bucket key marker account current
  bucket="$(bound .backend.bucket)"
  key="$(bound .backend.key)"
  account="$(bound .backendAccount)"
  marker="${key%/*}/.binding"
  current="$(aws sts get-caller-identity --query Account --output text)"
  [[ "$current" == "$account" ]] || return 1
  # A marca é criada somente para um destino novo, de forma condicional.
  if ! aws s3api get-object --bucket "$bucket" --key "$marker" --expected-bucket-owner "$account" /tmp/binding >/dev/null 2>/tmp/binding-error; then
    # Falhas de IAM ou rede não significam ausência de state.
    grep -Eq 'NoSuchKey|Not Found|\(404\)' /tmp/binding-error || return 1
    local existing
    existing="$(aws s3api list-objects-v2 --bucket "$bucket" --prefix "$key" --expected-bucket-owner "$account" --no-paginate --query 'KeyCount' --output text)" || return 1
    [[ "$existing" == 0 ]] || return 1
    bound .binding > /tmp/new-binding
    aws s3api put-object --bucket "$bucket" --key "$marker" --body /tmp/new-binding --if-none-match '*' --expected-bucket-owner "$account" >/dev/null 2>&1 || true
    aws s3api get-object --bucket "$bucket" --key "$marker" --expected-bucket-owner "$account" /tmp/binding >/dev/null || return 1
  fi
  [[ "$(cat /tmp/binding)" == "$(bound .binding)" ]]
}

initialize_backend() {
  local -a backend lock=()
  if [[ -f "$root/.terraform.lock.hcl" ]]; then lock=(-lockfile=readonly); fi
  mapfile -t backend < <(jq -r '.backend | to_entries[] | "-backend-config=\(.key)=\(.value)"' <<< "$EXECUTION_CONTEXT")
  "$IAC_BIN" -chdir="$root" init -input=false -no-color "${lock[@]}" "${backend[@]}"
}

workspace_integrity() {
  python3 /platform/scripts/workspace-integrity.py "$workspace" "$(bound .path)" "$(bound .revision)" "$(bound .binding)" "$intent_hash"
}

verify_integrity() {
  [[ "$MANIFEST_HASH" =~ ^[a-f0-9]{64}$ ]] || return 1
  [[ "$(digest "$workspace/integrity.json")" == "$MANIFEST_HASH" ]] || return 1
  workspace_integrity > /tmp/current-integrity.json || return 1
  cmp -s "$workspace/integrity.json" /tmp/current-integrity.json
}

plan_progress() {
  LC_ALL=C awk '
    /: (Refreshing state|Reading)\.\.\./ {
      match($0, /: (Refreshing state|Reading)\.\.\./)
      address = substr($0, 1, RSTART - 1)
      action = substr($0, RSTART + 2, RLENGTH - 2)
      # Omitir chaves de for_each e tudo que vem depois da ação, inclusive IDs.
      gsub(/\["([^"\\]|\\.)*"\]/, "[?]", address)
      if (address !~ /^[a-zA-Z0-9_.?\[\]-]+$/) {
        address = "(endereço omitido)"
      }
      print address ": " action
      fflush()
    }
    /Error acquiring the state lock/ && !lock++ {
      print "Erro no plan: não foi possível obter o lock do state."
      fflush()
    }
    /Error:/ && !diagnostic++ {
      print "O Terraform/OpenTofu reportou um erro durante o plan. Detalhes brutos foram omitidos."
      fflush()
    }
  '
}

plan() {
  local result=0 path="$1"
  local args=(-input=false -no-color -detailed-exitcode -lock-timeout=30s
              "-var-file=$workspace/variables.tfvars.json" "-out=$path")
  if [[ "$operation" == destroy ]]; then
    args+=(-destroy)
  fi
  if [[ "${2:-}" == review ]]; then
    local -a statuses
    # Publicar somente progresso conhecido e diagnósticos com texto fixo.
    # stdout fica reservado ao código de saída lido pelo chamador.
    if "$IAC_BIN" -chdir="$root" plan "${args[@]}" 2>&1 | plan_progress >&2; then
      result=0
    else
      statuses=("${PIPESTATUS[@]}")
      if [[ "${statuses[1]}" != 0 ]]; then
        echo 'Não foi possível processar a saída do plan.' >&2
        return 1
      fi
      result="${statuses[0]}"
    fi
  else
    "$IAC_BIN" -chdir="$root" plan "${args[@]}" >/dev/null 2>&1 || result=$?
  fi
  if [[ "$result" != 0 && "$result" != 2 ]]; then
    echo "$IAC_BIN plan retornou $result." >&2
    return 1
  fi
  printf '%s\n' "$result"
}

signature() {
  "$IAC_BIN" -chdir="$root" show -json "$1" |
    jq -cS '{resource_changes, resource_drift, output_changes}'
}

case "$1" in
  prepare)
    : > /tmp/execution-result
    : > /tmp/resolved-source
    mkdir -p "$workspace"
    if ! bind_state; then
      block StateBindingMismatch 'O backend já tem state sem vínculo, pertence a outro destino ou não pôde ser verificado.'
      exit 0
    fi
    iacstack resolve --reference "$(bound .revision)" --binding "$(bound .binding)"
    checkout "$workspace/source" "$(bound .revision)"
    real_root="$(realpath -e "$root")"
    config_root="$(realpath -e "$workspace/source/$(bound .configurationPath)")"
    [[ "$real_root" == "$workspace/source/"* && "$config_root" == "$workspace/source/"* ]]
    if [[ "$(bound '.target.type // ""')" == aws ]]; then
      jq -e .variables <<< "$EXECUTION_CONTEXT" > "$workspace/variables.tfvars.json"
    else
      jq -e --arg path "$config_root" '.variables + {config_root: $path}' \
        <<< "$EXECUTION_CONTEXT" > "$workspace/variables.tfvars.json"
    fi
    printf '%s\n' true > /tmp/allowed
    ;;
  init)
    bind_state
    initialize_backend
    ;;
  validate)
    bind_state
    initialize_backend
    "$IAC_BIN" -chdir="$root" validate -no-color
    ;;
  plan)
    bind_state
    if ! initialize_backend >/tmp/plan-init.log 2>&1; then
      cat /tmp/plan-init.log >&2
      exit 1
    fi
    code="$(plan "$saved" review)"
    "$IAC_BIN" -chdir="$root" show -json "$saved" > "$workspace/plan.json"
    jq -c --arg operation "$operation" --argjson exitCode "$code" \
      '{operation:$operation, target, variables, policyProfile, exitCode:$exitCode}' \
      <<< "$EXECUTION_CONTEXT" > "$workspace/policy-context.json"
    jq -cn --rawfile document "$workspace/plan.json" --rawfile context "$workspace/policy-context.json" \
      '{document:$document, context:$context}' > "$workspace/policy-input.json"
    digest "$saved" > /tmp/plan-hash
    "$IAC_BIN" -chdir="$root" show -no-color "$saved" |
      python3 /platform/scripts/redact-plan-log.py "$workspace/plan.json" |
      tee "$workspace/plan-review.txt"
    jq -r '
      [.resource_changes[]? | .change.actions] as $actions |
      ($actions | map(select(. == ["create"])) | length) as $create |
      ($actions | map(select(. == ["update"])) | length) as $update |
      ($actions | map(select(. == ["delete"])) | length) as $delete |
      ($actions | map(select(. == ["delete","create"] or . == ["create","delete"])) | length) as $replace |
      "Review plan · +\($create) ~\($update) -\($delete) · \($replace) replacements"
    ' "$workspace/plan.json" > /tmp/plan-summary
    digest "$workspace/plan.json" > /tmp/document-hash
    digest "$workspace/policy-context.json" > /tmp/context-hash
    printf '%s\n' "$code" > /tmp/plan-exit
    jq '[.resource_drift[]? | select(.change.actions != ["no-op"])] | length > 0' "$workspace/plan.json" > /tmp/drift-detected
    workspace_integrity > "$workspace/integrity.json"
    digest "$workspace/integrity.json" > /tmp/manifest-hash
    ;;
  decision)
    if ! jq -cers --arg doc "$DOCUMENT_HASH" --arg context "$CONTEXT_HASH" \
      --arg op "$operation" --arg profile "$(bound .policyProfile)" --argjson code "$PLAN_EXIT" '
      select(length == 1) | .[0] |
      select(.documentHash == $doc and .contextHash == $context and
             (.reason | type == "string" and length > 0) and
             .profile == $profile and (.modules | type == "array") and
             (.decision as $decision | ["AutoApply","RequireApproval","Deny","NoChanges"] | index($decision)) and
             (if $op == "destroy" then .decision == "RequireApproval" or .decision == "Deny" else true end) and
             (if .decision == "NoChanges" then $code == 0 else true end))
      | .decision
    ' <<< "$POLICY_RESULT" >/tmp/decision; then
      printf '%s\n' Error > /tmp/decision
    fi
    decision="$(< /tmp/decision)"
    phase=Running
    if [[ "$decision" == RequireApproval ]]; then phase=Waiting; fi
    iacstack progress --phase "$phase" --drift-detected="$DRIFT_DETECTED" \
      --detail "policyDecision=$decision" --detail "planHash=$PLAN_HASH" --detail "policyDigest=$(policy_digest)"
    ;;
  authorize)
    printf '%s\n' none > /tmp/apply-request
    : > /tmp/authorization-request
    : > /tmp/execution-result
    case "$DECISION" in
      AutoApply) [[ "$operation" == apply ]] ;;
      RequireApproval)
        if [[ "$APPROVAL" != Approve ]]; then
          iacstack result --outcome Blocked --reason ApprovalRejected --message 'A aprovação não foi concedida.'
          exit 0
        fi
        ;;
      NoChanges) iacstack result --outcome NoChanges --reason PlanNoChanges --message 'O plano não contém alterações.'; exit 0 ;;
      Deny) iacstack result --outcome Blocked --reason PolicyDenied --message 'A política do perfil bloqueou a alteração.'; exit 0 ;;
      *) iacstack result --outcome Blocked --reason PolicyError --message 'Decisão OPA inválida ou incompatível com o plano.'; exit 0 ;;
    esac
    printf '%s\n' "$PLAN_HASH" > /tmp/apply-request
    iacstack authorization request --token "$PLAN_HASH"
    ;;
  apply)
    # Verificar antes de init ou qualquer execução do código restaurado.
    if ! verify_integrity; then
      echo "Integridade do workspace diverge do manifesto do plan." >&2
      exit 1
    fi
    bind_state
    initialize_backend
    verify_integrity
    approved=/tmp/approved-plan.bin
    cp "$saved" "$approved"
    if [[ "$(digest "$approved")" != "$PLAN_HASH" ]]; then
      echo "Hash do plano salvo diverge." >&2
      exit 1
    fi
    plan "$workspace/revalidate.bin" >/dev/null
    signature "$approved" > /tmp/approved.signature
    signature "$workspace/revalidate.bin" > /tmp/current.signature
    if ! cmp -s /tmp/approved.signature /tmp/current.signature; then
      echo "O destino ou o state mudou desde o plan." >&2
      exit 1
    fi
    iacstack authorization claim --token "$PLAN_HASH" || {
      code=$?
      if [[ "$code" != 3 ]]; then exit "$code"; fi
      printf '%s\n' Cancelled > "$workspace/apply-status"
      exit 0
    }
    if ! "$IAC_BIN" -chdir="$root" apply -input=false -no-color -lock-timeout=30s "$approved" > "$workspace/apply.log" 2>&1; then
      echo "$IAC_BIN apply falhou. Consulte os logs e os artifacts autorizados da execução." >&2
      exit 1
    fi
    printf '%s\n' Applied > "$workspace/apply-status"
    ;;
  verify)
    if [[ "$(<"$workspace/apply-status")" == Cancelled ]]; then
      iacstack result --outcome Cancelled --reason ClaimUnavailable --message 'A execução não obteve o claim do plano.'
      exit 0
    fi
    bind_state
    initialize_backend
    if [[ -f "$root/verify.sh" ]]; then
      (cd "$root" && bash ./verify.sh)
    fi
    if [[ "$(plan "$workspace/verify.bin")" != 0 ]]; then
      echo "Plan pós-apply ainda apresenta mudanças." >&2
      exit 1
    fi
    iacstack result --outcome Verified --reason PlanVerified --message 'O plano aplicado foi verificado.'
    ;;
  cleanup)
    # Artifacts são mantidos pelo lifecycle S3; não apagar state ou binding.
    printf '%s\n' "Workspace efêmero; artifacts expiram pela política do bucket."
    ;;
  *) exit 2 ;;
esac

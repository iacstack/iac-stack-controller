#!/usr/bin/env bash
# Provision, reuse, or delete one explicitly named EKS homologation session.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

: "${EKS_OPERATION:?}" "${AWS_REGION:?}" "${AWS_ACCOUNT_ID:?}" "${EKS_LAB_BUCKET:?}" "${EKS_SESSION_ID:?}" "${EKS_TEST_OUTPUT_DIR:?}"
[[ $EKS_SESSION_ID =~ ^[a-z][a-z0-9-]{3,23}$ && $AWS_ACCOUNT_ID =~ ^[0-9]{12}$ ]]
[[ $(aws sts get-caller-identity --query Account --output text) == "$AWS_ACCOUNT_ID" ]]
CLUSTER="iacstack-e2e-${EKS_SESSION_ID}"
PREFIX="iacstack-eks-e2e/${EKS_SESSION_ID}"
manifest="s3://${EKS_LAB_BUCKET}/${PREFIX}/session.json"
mkdir -p "$EKS_TEST_OUTPUT_DIR"
metadata="$EKS_TEST_OUTPUT_DIR/session.json"
owns_endpoint=false
active_step=
step_started=0
progress() {
  [[ "${EKS_PROGRESS_FD:-}" == 3 ]] || return 0
  printf '[eks] %s\n' "$1" >&3 2>/dev/null || :
}
step_begin() {
  active_step="$1"
  step_started=$SECONDS
  progress "stage=$active_step status=START"
}
step_end() {
  local status="$1"
  local code="$2"
  [[ -n "$active_step" ]] || return 0
  progress "stage=$active_step status=$status elapsed_s=$((SECONDS - step_started)) exit=$code"
  active_step=
}
endpoint() {
  local config="$1" id
  id=$(aws eks update-cluster-config --name "$CLUSTER" --resources-vpc-config "$config" --query update.id --output text)
  for ((i=0;i<90;i++)); do
    status=$(aws eks describe-update --name "$CLUSTER" --update-id "$id" --query update.status --output text)
    case "$status" in Successful) return 0;; Failed|Cancelled) return 1;; esac
    sleep 10
  done
  return 1
}

# Restore private-only API access even if a test/build fails. Cancellation can
# prevent traps from running, so the next approved job also narrows the CIDR.
finish() {
  local original=$?
  set +e
  if (( original == 130 )); then step_end CANCELLED "$original";
  elif (( original != 0 )); then step_end FAIL "$original";
  else step_end PASS 0; fi
  if $owns_endpoint; then
    step_begin restore-private-endpoint
    for attempt in 1 2 3; do
      endpoint endpointPublicAccess=false,endpointPrivateAccess=true && break
      sleep 15
    done
    if [[ $attempt == 3 ]]; then
      closed=$(aws eks describe-cluster --name "$CLUSTER" --query cluster.resourcesVpcConfig.endpointPublicAccess --output text)
    else
      closed=false
    fi
    if [[ ${closed,,} == false ]]; then step_end PASS 0;
    else original=1; step_end FAIL 1; fi
  fi
  if (( original != 0 )); then
    aws cloudformation describe-stack-events --stack-name "$CLUSTER" --output json > "$EKS_TEST_OUTPUT_DIR/cfn-events.json" || :
  fi
  exit "$original"
}
trap finish EXIT
trap 'exit 130' INT TERM

get_stack() {
  aws cloudformation describe-stacks --stack-name "$CLUSTER" --output json
}
verify_stack() {
  local record="$1"
  jq -e --arg id "$EKS_SESSION_ID" --arg candidate "$EKS_CANDIDATE_SHA" '
    .Stacks[0].Tags as $t |
    any($t[]; .Key == "IaCStackLab" and .Value == "eks-e2e") and
    any($t[]; .Key == "IaCStackSession" and .Value == $id) and
    any($t[]; .Key == "IaCStackCandidate" and .Value == $candidate)
  ' "$record" >/dev/null
}
get_metadata() {
  aws s3 cp "$manifest" "$metadata" --only-show-errors
  jq -e --arg id "$EKS_SESSION_ID" --arg account "$AWS_ACCOUNT_ID" --arg region "$AWS_REGION"     '.session == $id and .account == $account and .region == $region and (.expires|type) == "number"' "$metadata" >/dev/null
}
runner_ip() {
  local addr
  addr=$(curl -fsS4 --proto '=https' --max-time 15 https://checkip.amazonaws.com)
  python3 -c 'import ipaddress,sys; ip=ipaddress.IPv4Address(sys.argv[1]); assert ip.is_global; print(str(ip)+"/32")' "$addr"
}

case "$EKS_OPERATION" in
  up)
    : "${EKS_CLUSTER_ROLE_ARN:?}" "${EKS_NODE_ROLE_ARN:?}" "${AWS_ROLE_ARN:?}" "${EKS_KUBERNETES_VERSION:?}"
    # Initial creation is private-only immediately, so no runner IP is needed.
    step_begin verify-fresh-session
    if get_stack > "$EKS_TEST_OUTPUT_DIR/exists.json" 2> "$EKS_TEST_OUTPUT_DIR/exists.err"; then
      echo 'Refusing to reuse an existing CloudFormation stack in up.' >&2; exit 1
    fi
    grep -qE '\(ValidationError\).*does not exist' "$EKS_TEST_OUTPUT_DIR/exists.err"
    if aws eks describe-cluster --name "$CLUSTER" > "$EKS_TEST_OUTPUT_DIR/exists.json" 2> "$EKS_TEST_OUTPUT_DIR/exists.err"; then
      echo 'Refusing to reuse an existing EKS cluster.' >&2; exit 1
    fi
    grep -q '(ResourceNotFoundException)' "$EKS_TEST_OUTPUT_DIR/exists.err"
    # The lab is single-operator and serialized; the private manifest cannot be reused.
    aws s3api list-object-versions --bucket "$EKS_LAB_BUCKET" --prefix "${PREFIX}/session.json" \
      > "$EKS_TEST_OUTPUT_DIR/exists.json"
    jq -e '(([.Versions[]?, .DeleteMarkers[]?] | length) == 0)' "$EKS_TEST_OUTPUT_DIR/exists.json" >/dev/null
    step_end PASS 0
    step_begin cloudformation-create
    expires=$(( $(date +%s) + 8 * 3600 ))
    mapfile -t azs < <(aws ec2 describe-availability-zones --filters Name=state,Values=available Name=zone-type,Values=availability-zone --query 'AvailabilityZones[].ZoneName' --output text | tr '\t' '\n' | sort)
    (( ${#azs[@]} >= 2 ))
    stack_id=$(aws cloudformation create-stack --stack-name "$CLUSTER" --template-body file://tests/eks/cluster.yaml \
      --on-failure ROLLBACK --timeout-in-minutes 55 \
      --parameters "ParameterKey=Session,ParameterValue=$EKS_SESSION_ID" "ParameterKey=ExpiresAt,ParameterValue=$expires" \
      "ParameterKey=KubernetesVersion,ParameterValue=$EKS_KUBERNETES_VERSION" \
      "ParameterKey=AvailabilityZoneA,ParameterValue=${azs[0]}" "ParameterKey=AvailabilityZoneB,ParameterValue=${azs[1]}" \
      "ParameterKey=ClusterRole,ParameterValue=$EKS_CLUSTER_ROLE_ARN" "ParameterKey=NodeRole,ParameterValue=$EKS_NODE_ROLE_ARN" \
      "ParameterKey=OperatorRole,ParameterValue=$AWS_ROLE_ARN" \
      --tags "Key=IaCStackLab,Value=eks-e2e" "Key=IaCStackSession,Value=$EKS_SESSION_ID" "Key=IaCStackExpiresAt,Value=$expires" "Key=IaCStackCandidate,Value=$EKS_CANDIDATE_SHA" \
      --query StackId --output text)
    jq -n --arg session "$EKS_SESSION_ID" --arg account "$AWS_ACCOUNT_ID" --arg region "$AWS_REGION" \
      --arg stack "$stack_id" --arg candidate "$EKS_CANDIDATE_SHA" --argjson expires "$expires" '{session:$session,account:$account,region:$region,stack:$stack,candidate:$candidate,expires:$expires}' > "$metadata"
    aws s3 cp "$metadata" "$manifest" --only-show-errors
    step_end PASS 0
    step_begin cloudformation-wait-create
    aws cloudformation wait stack-create-complete --stack-name "$stack_id"
    step_end PASS 0
    ;;
  test)
    step_begin verify-session
    get_metadata
    jq -e --arg candidate "$EKS_CANDIDATE_SHA" '.candidate == $candidate' "$metadata" >/dev/null
    (( $(jq -r .expires "$metadata") > $(date +%s) ))
    get_stack > "$EKS_TEST_OUTPUT_DIR/cfn.json"
    verify_stack "$EKS_TEST_OUTPUT_DIR/cfn.json"
    jq -e --arg stack "$(jq -r .stack "$metadata")" '.Stacks[0].StackId == $stack and .Stacks[0].StackStatus == "CREATE_COMPLETE"' "$EKS_TEST_OUTPUT_DIR/cfn.json" >/dev/null
    EKS_VPC_ID=$(jq -er '.Stacks[0].Outputs[] | select(.OutputKey == "VpcId") | .OutputValue' "$EKS_TEST_OUTPUT_DIR/cfn.json")
    export EKS_VPC_ID EKS_CLUSTER_NAME="$CLUSTER" EKS_SESSION_PREFIX="$PREFIX"
    export KUBECONFIG="$EKS_TEST_OUTPUT_DIR/kubeconfig"
    ip=$(runner_ip)
    step_end PASS 0
    step_begin connect-to-cluster
    owns_endpoint=true
    endpoint "endpointPublicAccess=true,endpointPrivateAccess=true,publicAccessCidrs=$ip"
    export EKS_KUBE_CONTEXT="${CLUSTER}-${EKS_TEST_RUN_ID}"
    aws eks update-kubeconfig --name "$CLUSTER" --kubeconfig "$KUBECONFIG" --alias "$EKS_KUBE_CONTEXT" >/dev/null
    [[ $(kubectl --kubeconfig "$KUBECONFIG" config current-context) == "$EKS_KUBE_CONTEXT" ]]
    kubectl wait --for=condition=Ready node --all --timeout=180s
    step_end PASS 0
    # Named subsets keep the full profile intact and isolate a disruptive retest.
    case "$EKS_TEST_SUITE" in
      tekton-tail|tekton-apply|tekton-requests)
        export EKS_NATIVE_SEGMENT="$EKS_TEST_SUITE"
        export EKS_TEST_SUITE=tekton-native
        ;;
    esac
    step_begin prepare-test-images
    bash tests/eks/prepare-test.sh
    step_end PASS 0
    source "$EKS_TEST_OUTPUT_DIR/images.env"
    # Never ship kubeconfig to S3; CI evidence uploads an explicit allowlist.
    case "${EKS_TEST_ENGINE:-both}" in
      both) engines=(terraform tofu);;
      terraform|tofu) engines=("$EKS_TEST_ENGINE");;
      *) exit 2;;
    esac
    suite_exit=0
    for engine in "${engines[@]}"; do
      mkdir -p "$EKS_TEST_OUTPUT_DIR/$engine"
      step_begin "suite-$engine"
      if EKS_TEST_ENGINE="$engine" EKS_TEST_RUN_ID="$EKS_TEST_RUN_ID-$engine" \
           EKS_TEST_OUTPUT_DIR="$EKS_TEST_OUTPUT_DIR/$engine" bash tests/eks/run-tests.sh; then
        step_end PASS 0
      else
        step_end FAIL "$?"
        suite_exit=1
      fi
    done
    exit "$suite_exit"
    ;;
  down)
    [[ ${EKS_DESTROY_CONFIRM:-} == "$CLUSTER" ]] || { echo 'Expected exact lab cluster name as teardown confirmation.'; exit 2; }
    step_begin verify-session
    # Tagged CloudFormation ownership is authoritative, even if setup failed
    # between creating the stack and writing the manifest.
    record="$EKS_TEST_OUTPUT_DIR/cfn.json"
    already_deleted=false
    if ! get_stack > "$record" 2> "$EKS_TEST_OUTPUT_DIR/cfn-describe.err"; then
      grep -qE '\(ValidationError\).*does not exist' "$EKS_TEST_OUTPUT_DIR/cfn-describe.err" || {
        cat "$EKS_TEST_OUTPUT_DIR/cfn-describe.err" >&2
        exit 1
      }
      # Resume a failed workspace cleanup only with the archived, tagged stack.
      get_metadata
      archived_id=$(jq -er '.stack | strings | select(length > 0)' "$metadata")
      aws cloudformation describe-stacks --stack-name "$archived_id" --output json > "$record"
      jq -e --arg id "$archived_id" --arg name "$CLUSTER" '
        .Stacks[0] | .StackId == $id and .StackName == $name and .StackStatus == "DELETE_COMPLETE"
      ' "$record" >/dev/null
      already_deleted=true
    fi
    verify_stack "$record"
    id=$(jq -er '.Stacks[0].StackId' "$record")
    step_end PASS 0
    if $already_deleted; then
      step_begin list-archived-resources
      aws cloudformation list-stack-resources --stack-name "$id" --output json > "$EKS_TEST_OUTPUT_DIR/own-resources.json"
      step_end PASS 0
    else
      step_begin inventory-owned-resources
      # Every inventory read is inside the guard: discovery failures must not
      # prevent deletion of the stack whose ownership was already verified.
      if aws cloudformation list-stack-resources --stack-name "$id" --output json > "$EKS_TEST_OUTPUT_DIR/own-resources.json" &&
         python3 tests/eks/v050/inventory.py before; then
        step_end PASS 0
      else
        printf '%s\n' '{"status":"BLOCKED","stage":"owned-resource-inventory-before"}' > "$EKS_TEST_OUTPUT_DIR/v050-inventory-blocked.json"
        step_end FAIL 1
      fi
      step_begin cloudformation-delete
      aws cloudformation delete-stack --stack-name "$id"
      step_end PASS 0
      step_begin cloudformation-wait-delete
      aws cloudformation wait stack-delete-complete --stack-name "$id"
      step_end PASS 0
    fi
    step_begin verify-cluster-absent
    if aws eks describe-cluster --name "$CLUSTER" > "$EKS_TEST_OUTPUT_DIR/deleted.json" 2> "$EKS_TEST_OUTPUT_DIR/deleted.err"; then
      echo 'The exact EKS cluster still exists after CloudFormation teardown.' >&2; exit 1
    fi
    grep -q '(ResourceNotFoundException)' "$EKS_TEST_OUTPUT_DIR/deleted.err"
    step_end PASS 0
    if $already_deleted; then
      # No pre-delete snapshot in a new job. Report this narrower proof explicitly.
      step_begin verify-archived-vpc-gateway-tagged-volumes
      python3 tests/eks/v050/inventory.py archived
    else
      step_begin verify-owned-compute-network-absent
      python3 tests/eks/v050/inventory.py after
    fi
    step_end PASS 0
    step_begin cleanup-transient-workspace
    python3 tests/eks/cleanup_workspace.py
    step_end PASS 0
    # Retain Terraform state/locks, review artifacts, diagnostics and bootstrap IAM.
    ;;
  *) exit 2;;
esac

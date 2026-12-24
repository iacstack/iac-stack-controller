#!/usr/bin/env bash
# Prepare shared Argo and build the exact checked-out candidate into private ECR.
set -euo pipefail

prepare_phase=""
temporary_key=""
cli_container=""

prepare_emit() {
  local status="$1"
  printf '[eks] prepare-stage=%s status=%s\n' "$prepare_phase" "$status" >&2
  if [[ ${EKS_PROGRESS_FD:-} == 3 ]]; then
    printf '[eks] prepare-stage=%s status=%s\n' "$prepare_phase" "$status" >&3
  fi
}

prepare_begin() {
  [[ -z "$prepare_phase" ]] || prepare_emit PASS
  prepare_phase="$1"
  prepare_emit START
}

prepare_finish() {
  local rc=$?
  trap - EXIT
  if [[ -n "$prepare_phase" ]]; then
    if ((rc == 0)); then prepare_emit PASS; else prepare_emit FAIL; fi
  fi
  [[ -z "$temporary_key" ]] || rm -f -- "$temporary_key" || true
  [[ -z "$cli_container" ]] || docker rm "$cli_container" >/dev/null 2>&1 || true
  exit "$rc"
}
trap prepare_finish EXIT

prepare_begin candidate-source
: "${EKS_ARTIFACT_ROLE_ARN:?}" "${EKS_CLUSTER_NAME:?}" "${EKS_TEST_OUTPUT_DIR:?}" "${ECR_REPOSITORY:?}"
[[ "$ECR_REPOSITORY" == iacstack-e2e ]]
sha=${EKS_CANDIDATE_SHA:?}
context=${EKS_CANDIDATE_DIR:?}
[[ $(git -C "$context" rev-parse HEAD) == "$sha" && $(git -C "$context" rev-parse 'HEAD^{tree}') == "$EKS_EXPECTED_CANDIDATE_TREE" ]]
[[ -z "$(git -C "$context" status --porcelain)" ]]
# Repeat the ignore-aware frozen-input check immediately before any image build.
python3 tests/eks/v050/preflight.py source
run=${EKS_TEST_RUN_ID:?}
[[ $run =~ ^[0-9]+-[0-9]+$ ]]
[[ "$EKS_TEST_ENGINE" =~ ^(terraform|tofu)$ ]]
for stage in controller e2e-runner-terraform e2e-runner-opentofu; do
  grep -Eq "^FROM .+ AS ${stage}$" "$context/Dockerfile"
done
[[ -f "$context/examples/composable-pipeline/kubectl-iacstack" ]]

if [[ "$EKS_TEST_SUITE" != tekton-native ]]; then
prepare_begin pod-identity
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER_NAME" --namespace argo-workflows \
  --service-account argo-workflows-server --output json > "$EKS_TEST_OUTPUT_DIR/argo-identity.json"
association=$(jq -r '.associations[0].associationId // empty' "$EKS_TEST_OUTPUT_DIR/argo-identity.json")
if [[ -z "$association" ]]; then
  aws eks create-pod-identity-association --cluster-name "$EKS_CLUSTER_NAME" --namespace argo-workflows \
    --service-account argo-workflows-server --role-arn "$EKS_ARTIFACT_ROLE_ARN" >/dev/null
else
  [[ $(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER_NAME" --association-id "$association" \
      --query association.roleArn --output text) == "$EKS_ARTIFACT_ROLE_ARN" ]]
fi

prepare_begin argo-chart
chart="$EKS_TEST_OUTPUT_DIR/argo-workflows-2.0.20.tgz"
curl --fail --silent --show-error --location --retry 3 --max-time 90 \
  "https://github.com/argoproj/argo-helm/releases/download/argo-workflows-2.0.20/argo-workflows-2.0.20.tgz?run=${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}" -o "$chart"
echo "df3d4983a9718ab439da50073069fc952ab355a753e74888b6c5137b2e22ebf5  $chart" | sha256sum --check
prepare_begin argo-tls
# Bind the documented terminal client to a known certificate. The API publishes
# only the leaf certificate to the job; the private key stays in a lab TLS Secret.
tls_settings="$EKS_TEST_OUTPUT_DIR/argo-terminal-values.yaml"
cat > "$tls_settings" <<'YAML'
server:
  extraArgs:
  - --tls-certificate-secret-name=iacstack-e2e-argo-tls
YAML
kubectl create namespace argo-workflows --dry-run=client -o yaml | kubectl apply -f - >/dev/null
tls_secret=iacstack-e2e-argo-tls
cert="$EKS_TEST_OUTPUT_DIR/argo-terminal-ca.crt"
if [[ -z $(kubectl -n argo-workflows get secret "$tls_secret" --ignore-not-found -o name) ]]; then
  temporary_key=$(mktemp "$EKS_TEST_OUTPUT_DIR/argo-terminal-key.XXXXXX")
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 -sha256 \
    -keyout "$temporary_key" -out "$cert" -subj '/CN=iacstack-e2e-argo-server' \
    -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    -addext 'extendedKeyUsage=serverAuth' >/dev/null 2>&1
  kubectl -n argo-workflows create secret tls "$tls_secret" --cert="$cert" --key="$temporary_key" >/dev/null
  rm -f -- "$temporary_key"
  temporary_key=""
else
  kubectl -n argo-workflows get secret "$tls_secret" -o jsonpath='{.data.tls\.crt}' | base64 --decode > "$cert"
fi
openssl x509 -in "$cert" -checkend 3600 -noout >/dev/null
prepare_begin argo-rollout
if ! kubectl -n argo-workflows get deployment argo-workflows-server -o json 2>/dev/null | jq -e \
  --arg arg "--tls-certificate-secret-name=$tls_secret" \
  '.spec.template.spec.containers[] | .args[] | select(. == $arg)' >/dev/null; then
  helm upgrade --install argo-workflows "$chart" -n argo-workflows --create-namespace \
    -f tests/e2e/fixtures/argo-values.yaml -f "$tls_settings" --set singleNamespace=false --set controller.extraEnv[0].name=DEFAULT_REQUEUE_TIME --set-string controller.extraEnv[0].value=1s --wait --timeout 7m
fi
kubectl -n argo-workflows rollout status deployment/argo-workflows-server --timeout=180s
kubectl -n argo-workflows rollout status deployment/argo-workflows-workflow-controller --timeout=180s
[[ $(kubectl -n argo-workflows get deployment argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}') == argo-workflows-server ]]

fi
prepare_begin registry-login
host="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
export DOCKER_CONFIG="$RUNNER_TEMP/iacstack-docker"
mkdir -m 700 -p "$DOCKER_CONFIG"
aws ecr get-login-password | docker login --username AWS --password-stdin "$host"
with_policy_gate=false
if [[ ${EKS_TEST_SUITE:-} == full || ${EKS_TEST_SUITE:-} == policy-gate || "$EKS_TEST_SUITE" == tekton-native ]]; then
  : "${EKS_POLICY_GATE_BUILD_DIR:?missing verified Policy Gate release}"
  [[ -x "$EKS_POLICY_GATE_BUILD_DIR/iac-policy-gate" && -d "$EKS_POLICY_GATE_BUILD_DIR/third-party" ]]
  with_policy_gate=true
fi
# Read by digest, not by mutable label, when deploying.
for name in controller "$EKS_TEST_ENGINE"; do
  prepare_begin "$name-image"
  tag="${sha}-$run-$name"
  case "$name" in
    controller) target=controller;;
    terraform) target=e2e-runner-terraform;;
    tofu) target=e2e-runner-opentofu;;
  esac
  if probe=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text 2>&1); then
    echo 'Run-scoped ECR tag already exists; refusing to reuse it.' >&2
    exit 1
  elif [[ "$probe" != *'(ImageNotFoundException) when calling the DescribeImages operation'* ]]; then
    # Keep the original error in private evidence; never send it to FD 3.
    printf '%s\n' "$probe" >&2
    exit 1
  fi
  docker buildx build --label "org.opencontainers.image.revision=$sha" --platform linux/amd64 --target "$target" --provenance=false \
      -t "$host/$ECR_REPOSITORY:$tag" --push "$context" >&2
  digest=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
  echo "Candidate lab image: $name sha=$sha digest=$digest" >> "${GITHUB_STEP_SUMMARY:?}"
  printf 'export EKS_%s_IMAGE=%q\n' "${name^^}" "$host/$ECR_REPOSITORY@$digest"
done > "$EKS_TEST_OUTPUT_DIR/images.env"

# Extract the CLI from the candidate image without running it on the job host.
# Both engine images package the same candidate CLI build.
prepare_begin terminal-cli
cli_dir="$EKS_TEST_OUTPUT_DIR/terminal-bin"
mkdir -p -- "$cli_dir"
source "$EKS_TEST_OUTPUT_DIR/images.env"
runner_var="EKS_${EKS_TEST_ENGINE^^}_IMAGE"
runner_image="${!runner_var}"
docker pull --platform linux/amd64 "$runner_image" >&2
[[ $(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$runner_image") == "$sha" ]]
cli_container=$(docker create --platform linux/amd64 "$runner_image" /bin/false)
docker cp "$cli_container:/usr/local/bin/iacstack" "$cli_dir/iacstack"
[[ -x "$cli_dir/iacstack" ]]
install -m 0755 "$context/examples/composable-pipeline/kubectl-iacstack" "$cli_dir/kubectl-iacstack"
cli_help=$(PATH="$cli_dir:$PATH" "$cli_dir/kubectl-iacstack" list --help)
[[ "$cli_help" == 'Usage: kubectl iacstack list '* && "$cli_help" == *'--state STATE'* ]]
printf 'export EKS_TERMINAL_BIN=%q\nexport EKS_TERMINAL_CA=%q\n' "$cli_dir" "${cert:-}" >> "$EKS_TEST_OUTPUT_DIR/images.env"

# Policy Gate is a lab-only derivative of the immutable candidate runner.
if [[ "$with_policy_gate" == true ]]; then
  prepare_begin policy-gate-image
  tag="${sha}-$run-policy"
  docker buildx build --platform linux/amd64 --provenance=false --push \
    -t "$host/$ECR_REPOSITORY:$tag" \
    --build-arg "BASE_IMAGE=$runner_image" \
    -f tests/eks/policy-gate/candidate-runner.Dockerfile "$EKS_POLICY_GATE_BUILD_DIR" >&2
  digest=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
  printf 'export EKS_POLICY_GATE_IMAGE=%q\n' "$host/$ECR_REPOSITORY@$digest" >> "$EKS_TEST_OUTPUT_DIR/images.env"
fi

# Private, session-scoped derivatives only. Never modify or distribute release images.
case "$EKS_TEST_SUITE" in
  tekton-native)
    prepare_begin tekton-infrastructure-image
    # Package only reviewed files. Reuse the already verified Policy Gate binary.
    stage=$(mktemp -d "$RUNNER_TEMP/eks-native.XXXXXX")
    cp "$context/examples/tekton/execute.py" "$stage/"
    cp -R "$context/examples/composable-pipeline/"{scripts,policy} "$stage/"
    cp -R tests/eks/policy-gate "$stage/"
    cp tests/eks/rfc/native_build.py tests/eks/policy_gate.py "$stage/"
    cp tests/eks/suite/interruption/forward.sh "$stage/"
    cp tests/eks/rfc/check.py "$stage/"
    tag="$sha-$run-native"
    docker buildx build --platform linux/amd64 --provenance=false --push \
      -t "$host/$ECR_REPOSITORY:$tag" --build-arg "BASE_IMAGE=$host/$ECR_REPOSITORY@$digest" \
      --build-arg "SOURCE_SHA=$GITHUB_SHA" -f tests/eks/rfc/native.Dockerfile "$stage" >&2
    native_digest=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
    [[ "$native_digest" =~ ^sha256:[0-9a-f]{64}$ ]]
    printf 'export EKS_COMPANION_IMAGE=%q\n' "$host/$ECR_REPOSITORY@$native_digest" >> "$EKS_TEST_OUTPUT_DIR/images.env"
    ;;
  impact|rfc|tekton)
    prepare_begin companion-image
    tag="$sha-$run-companion"
    if [[ "$EKS_TEST_SUITE" == tekton ]]; then
      docker buildx build --platform linux/amd64 --provenance=false --push \
        -t "$host/$ECR_REPOSITORY:$tag" --build-arg "BASE_IMAGE=$runner_image" \
        -f tests/eks/rfc/tekton.Dockerfile "$context/examples/tekton" >&2
    else
      docker buildx build --platform linux/amd64 --provenance=false --push \
        -t "$host/$ECR_REPOSITORY:$tag" --build-arg "SOURCE_SHA=$GITHUB_SHA" \
        -f tests/eks/rfc/check.Dockerfile tests/eks/rfc >&2
    fi
    digest=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
    printf 'export EKS_COMPANION_IMAGE=%q\n' "$host/$ECR_REPOSITORY@$digest" >> "$EKS_TEST_OUTPUT_DIR/images.env"
    ;;
esac

#!/usr/bin/env bash
# Prepare shared Argo and build the exact checked-out candidate into private ECR.
set -euo pipefail
: "${EKS_ARTIFACT_ROLE_ARN:?}" "${EKS_CLUSTER_NAME:?}" "${EKS_TEST_OUTPUT_DIR:?}" "${ECR_REPOSITORY:?}"
[[ "$ECR_REPOSITORY" == iacstack-e2e ]]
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

chart="$EKS_TEST_OUTPUT_DIR/argo-workflows-2.0.20.tgz"
curl --fail --silent --show-error --location --retry 3 --max-time 90 \
  "https://github.com/argoproj/argo-helm/releases/download/argo-workflows-2.0.20/argo-workflows-2.0.20.tgz?run=${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}" -o "$chart"
echo "df3d4983a9718ab439da50073069fc952ab355a753e74888b6c5137b2e22ebf5  $chart" | sha256sum --check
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
  key=$(mktemp "$EKS_TEST_OUTPUT_DIR/argo-terminal-key.XXXXXX")
  trap 'rm -f -- "$key"' EXIT
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 -sha256 \
    -keyout "$key" -out "$cert" -subj '/CN=iacstack-e2e-argo-server' \
    -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    -addext 'extendedKeyUsage=serverAuth' >/dev/null 2>&1
  kubectl -n argo-workflows create secret tls "$tls_secret" --cert="$cert" --key="$key" >/dev/null
  rm -f -- "$key"
  trap - EXIT
else
  kubectl -n argo-workflows get secret "$tls_secret" -o jsonpath='{.data.tls\.crt}' | base64 --decode > "$cert"
fi
openssl x509 -in "$cert" -checkend 3600 -noout >/dev/null
if ! kubectl -n argo-workflows get deployment argo-workflows-server -o json 2>/dev/null | jq -e \
  --arg arg "--tls-certificate-secret-name=$tls_secret" \
  '.spec.template.spec.containers[] | .args[] | select(. == $arg)' >/dev/null; then
  helm upgrade --install argo-workflows "$chart" -n argo-workflows --create-namespace \
    -f tests/e2e/fixtures/argo-values.yaml -f "$tls_settings" --set singleNamespace=false --wait --timeout 7m
fi
kubectl -n argo-workflows rollout status deployment/argo-workflows-server --timeout=180s
kubectl -n argo-workflows rollout status deployment/argo-workflows-workflow-controller --timeout=180s
[[ $(kubectl -n argo-workflows get deployment argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}') == argo-workflows-server ]]

sha=${EKS_CANDIDATE_SHA:?}
context=${EKS_CANDIDATE_DIR:?}
[[ $(git -C "$context" rev-parse HEAD) == "$sha" && $(git -C "$context" rev-parse 'HEAD^{tree}') == "$EKS_EXPECTED_CANDIDATE_TREE" ]]
[[ -z "$(git -C "$context" status --porcelain)" ]]
run=${EKS_TEST_RUN_ID:?}
[[ $run =~ ^[0-9]+-[0-9]+$ ]]
host="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
export DOCKER_CONFIG="$RUNNER_TEMP/iacstack-docker"
mkdir -m 700 -p "$DOCKER_CONFIG"
aws ecr get-login-password | docker login --username AWS --password-stdin "$host"
with_policy_gate=false
if [[ ${EKS_TEST_SUITE:-} == full || ${EKS_TEST_SUITE:-} == policy-gate ]]; then
  : "${EKS_POLICY_GATE_BUILD_DIR:?missing verified Policy Gate release}"
  [[ -x "$EKS_POLICY_GATE_BUILD_DIR/iac-policy-gate" && -d "$EKS_POLICY_GATE_BUILD_DIR/third-party" ]]
  with_policy_gate=true
fi
# Read by digest, not by mutable label, when deploying.
for name in controller terraform tofu; do
  tag="${sha}-$run-$name"
  case "$name" in
    controller) target=controller;;
    terraform) target=e2e-runner-terraform;;
    tofu) target=e2e-runner-opentofu;;
  esac
  if digest=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text); then
    echo 'Run-scoped ECR tag already exists; refusing to reuse it.' >&2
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
cli_dir="$EKS_TEST_OUTPUT_DIR/terminal-bin"
mkdir -p -- "$cli_dir"
source "$EKS_TEST_OUTPUT_DIR/images.env"
docker pull --platform linux/amd64 "$EKS_TERRAFORM_IMAGE" >&2
container=$(docker create --platform linux/amd64 "$EKS_TERRAFORM_IMAGE" /bin/false)
trap 'docker rm "$container" >/dev/null 2>&1 || true' EXIT
docker cp "$container:/usr/local/bin/iacstack" "$cli_dir/iacstack"
install -m 0755 examples/composable-pipeline/kubectl-iacstack "$cli_dir/kubectl-iacstack"
printf 'export EKS_TERMINAL_BIN=%q\nexport EKS_TERMINAL_CA=%q\n' "$cli_dir" "$cert" >> "$EKS_TEST_OUTPUT_DIR/images.env"

# Policy Gate is a lab-only derivative of the immutable candidate runner.
if [[ "$with_policy_gate" == true ]]; then
  tag="${sha}-$run-policy"
  docker buildx build --platform linux/amd64 --provenance=false --push \
    -t "$host/$ECR_REPOSITORY:$tag" \
    --build-arg "BASE_IMAGE=$EKS_TERRAFORM_IMAGE" \
    -f tests/eks/policy-gate/candidate-runner.Dockerfile "$EKS_POLICY_GATE_BUILD_DIR" >&2
  digest=$(aws ecr describe-images --repository-name "$ECR_REPOSITORY" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
  printf 'export EKS_POLICY_GATE_IMAGE=%q\n' "$host/$ECR_REPOSITORY@$digest" >> "$EKS_TEST_OUTPUT_DIR/images.env"
fi

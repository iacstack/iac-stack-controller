#!/usr/bin/env bash
set -Eeuo pipefail
trap 'printf "Acceptance assertion failed at script line %s (exit %s)\n" "$LINENO" "$?" >&2' ERR
: "${GITHUB_WORKSPACE:?}" "${GITHUB_STEP_SUMMARY:?}"
[[ "$VERSION" == v0.5.0 && "$ENGINE" =~ ^(terraform|tofu)$ && "$MODE" =~ ^(install|upgrade)$ ]]
input_mode="${ACCEPTANCE_INPUT_MODE:-external}"
[[ "$input_mode" == external || "$input_mode" == producer-in-job ]]
[[ "$CANDIDATE_SHA" =~ ^[a-f0-9]{40}$ && "$ACCEPTED_MANIFEST_SHA256" =~ ^[a-f0-9]{64}$ ]]
if [[ "$input_mode" == external ]]; then [[ "$EVIDENCE_RUN_ID" =~ ^[0-9]+$ ]]; fi
candidate_dir="${CANDIDATE_DIR:-$GITHUB_WORKSPACE/candidate}"
assertions_complete=false
ref="$CANDIDATE_SHA"
tree="$(git -C "$candidate_dir" rev-parse 'HEAD^{tree}')"
repo=iacstack/iac-stack-controller
if [[ "$input_mode" == external ]]; then
run="$(gh api "repos/$repo/actions/runs/$EVIDENCE_RUN_ID")"
jq -e --arg ref "$ref" --arg repo "$repo" '
  .repository.full_name == $repo and .head_repository.full_name == $repo
  and .head_sha == $ref and .head_branch == "test/release-homologation"
  and .event == "workflow_dispatch" and .conclusion == "success"
  and .path == ".github/workflows/release-candidate.yml"
' <<<"$run" >/dev/null
gh api "repos/$repo/actions/runs/$EVIDENCE_RUN_ID/jobs?filter=latest&per_page=100" |
  jq -e '[.jobs[] | select(.name == "Package unpublished OCI bundle" and .conclusion == "success")]|length == 1' >/dev/null
gh api "repos/$repo/actions/runs/$EVIDENCE_RUN_ID/artifacts?name=release-candidate-bundle" |
  jq -e '[.artifacts[]|select(.name=="release-candidate-bundle" and .expired==false)]|length==1' >/dev/null
unset run
fi
input_helper="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/acceptance-input.py"
cd "$candidate_dir"
[[ "$(git rev-parse HEAD)" == "$ref" && "$(git rev-parse 'HEAD^{tree}')" == "$tree" ]]
work="$(mktemp -d)"
suffix="$(basename "$work" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9' | tail -c 10)"
cluster="iacstack-accept-$ENGINE-$MODE-$suffix"
owner="acceptance:$cluster"
network_id=""
cluster_started=false
node="$cluster-control-plane"
baseline="$GITHUB_WORKSPACE/tests/acceptance/v050-published-baseline.json"
if [[ "$input_mode" == producer-in-job ]]; then
  baseline="$(dirname -- "$input_helper")/../../tests/acceptance/v050-published-baseline.json"
fi
[[ -f "$baseline" ]]
if [[ "$input_mode" == producer-in-job ]]; then
  export BUNDLE="${LOCAL_BUNDLE:?}"
else
  export BUNDLE="$work/bundle"
fi
export KUBECONFIG="$work/kubeconfig" DOCKER_CONFIG="$work/docker-config" HELM_REGISTRY_CONFIG="$work/helm.json"
mkdir "$DOCKER_CONFIG"
cli_container=""
capture_kind_ownership() {
  local ids inspected="$work/kind-inspected.json" proof="$work/kind-owner-next.json"
  ids="$(docker ps -aq --no-trunc --filter "label=io.x-k8s.kind.cluster=$cluster")" || return 1
  if [[ -z "$ids" ]]; then
    # A successful empty listing cannot identify anonymous volumes from a node
    # that disappeared before capture. Require its earlier positive receipt.
    if [[ -s "$work/kind-owner.json" ]] && jq -e --arg node "/$node" '
      length == 1 and .[0].name == $node and
      (.[0].id | type == "string" and length > 0) and
      (.[0].volumes | type == "array" and length > 0 and all(.[]; type == "string" and length > 0))
    ' "$work/kind-owner.json" >/dev/null; then
      return 0
    fi
    echo "UNKNOWN Kind ownership: node absent before a valid ID/mount receipt" >&2
    return 1
  fi
  docker inspect "$ids" > "$inspected" || return 1
  jq -e --arg id "$ids" --arg node "/$node" --arg cluster "$cluster" '
    length == 1 and all(.[]; .Id == $id and .Name == $node and
      .Config.Labels["io.x-k8s.kind.cluster"] == $cluster and
      (.NetworkSettings.Networks | has($cluster)) and
      any(.Mounts[]?; .Type == "volume" and .Destination == "/var") and
      all(.Mounts[]? | select(.Type == "volume"); (.Name | type == "string" and length > 0)))' \
    "$inspected" >/dev/null || return 1
  jq '[.[] | {id:.Id, name:.Name, volumes:[.Mounts[]? | select(.Type == "volume") | .Name]}]' \
    "$inspected" > "$proof" || return 1
  if [[ -f "$work/kind-owner.json" ]]; then
    cmp "$proof" "$work/kind-owner.json" || return 1
  else
    mv "$proof" "$work/kind-owner.json" || return 1
  fi
}
assert_kind_absence() {
  # Both listings must succeed; daemon errors are never absence evidence.
  docker container ls -aq --no-trunc > "$work/containers-after.txt" || return 1
  docker volume ls --format '{{.Name}}' > "$work/volumes-after.txt" || return 1
  python3 - "$work" <<'PY'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
containers = set((root / "containers-after.txt").read_text().splitlines())
volumes = set((root / "volumes-after.txt").read_text().splitlines())
for node in json.loads((root / "kind-owner.json").read_text()):
    if node["id"] in containers or any(v in volumes for v in node["volumes"]):
        raise SystemExit("Owned node or actual mounted volume remains")
PY
}
cleanup() {
  local code=$? remaining actual cleanup_complete=true
  trap - EXIT
  if (( code != 0 )) && [[ -s "$KUBECONFIG" ]]; then
    kubectl -n platform-system get iacstack hello-stack -o json |
      jq -c '{execution:.status.execution|{result,reason,sequence}, conditions:[.status.conditions[]?|{type,status,reason}]}' || true
    kubectl -n argo-workflows get workflows,pods --no-headers || true
  fi
  if [[ -n "$cli_container" ]]; then docker rm "$cli_container" >/dev/null || { code=1; cleanup_complete=false; }; fi
  if [[ "$cluster_started" == true ]]; then
    if capture_kind_ownership && kind delete cluster --name "$cluster" &&
      remaining="$(kind get clusters)" && ! grep -Fxq "$cluster" <<<"$remaining" && assert_kind_absence; then
      echo "Kind nodes/actual mounted volumes teardown: PASS" >> "$GITHUB_STEP_SUMMARY"
    else
      echo "Kind cleanup/absence not proven; preserve exact ownership for review" >&2
      code=1; cleanup_complete=false
    fi
  fi
  if [[ -n "$network_id" ]]; then
    if docker network inspect "$network_id" | jq -e --arg owner "$owner" '
      length == 1 and .[0].Labels["io.iacstack.acceptance.owner"] == $owner and
      (.[0].Containers | length) == 0' >/dev/null && docker network rm "$network_id" >/dev/null; then
      echo "Dedicated network teardown: PASS" >> "$GITHUB_STEP_SUMMARY"
    else code=1; cleanup_complete=false; fi
  fi
  if [[ -f "$work/kind-owner.json" ]]; then
    echo "Kind ownership receipt (IDs and actual mounted volumes):" >> "$GITHUB_STEP_SUMMARY"
    jq -c . "$work/kind-owner.json" >> "$GITHUB_STEP_SUMMARY" || { code=1; cleanup_complete=false; }
  fi
  if [[ "${input_mode:-external}" == producer-in-job && -s "$work/input-binding.json" ]]; then
    python3 "$input_helper" receipt --binding "$work/input-binding.json" --exit-code "$code" \
      --assertions-complete "$assertions_complete" --cleanup-complete "$cleanup_complete" || code=1
  fi
  rm -rf -- "$work"
  exit "$code"
}
trap cleanup EXIT
if [[ "$input_mode" == producer-in-job ]]; then
  python3 "$input_helper" validate > "$work/input-binding.json"
else
  gh run download "$EVIDENCE_RUN_ID" --repo "$repo" --name release-candidate-bundle --dir "$BUNDLE"
fi
echo "$ACCEPTED_MANIFEST_SHA256  $BUNDLE/manifest.json" | sha256sum -c
jq -e --arg ref "$ref" --arg tree "$tree" --arg v "$VERSION" '
  .source_sha==$ref and .source_tree==$tree and .version==$v
' "$BUNDLE/manifest.json" >/dev/null
{
  echo "### $ENGINE / $MODE"
  echo "Bundle SHA-256: $ACCEPTED_MANIFEST_SHA256"
  echo "Source: $ref and tree $tree; package run $EVIDENCE_RUN_ID."
  jq -r '.digests|to_entries[]|"\(.key): \(.value)"' "$BUNDLE/manifest.json"
} >> "$GITHUB_STEP_SUMMARY"
unset GH_TOKEN
if [[ "$input_mode" == producer-in-job ]]; then
  bash "$(dirname -- "$input_helper")/release-bundle.sh" load-local
else
  bash .github/ci/release-bundle.sh load-local
fi
remaining="$(kind get clusters)"
! grep -Fxq "$cluster" <<<"$remaining"
! docker network inspect "$cluster" >/dev/null 2>&1
network_id="$(docker network create --label "io.iacstack.acceptance.owner=$owner" "$cluster")"
export KIND_EXPERIMENTAL_DOCKER_NETWORK="$cluster"
cluster_started=true
kind create cluster --name "$cluster" --kubeconfig "$KUBECONFIG" --wait 180s
[[ "$(kubectl config current-context)" == "kind-$cluster" ]]
capture_kind_ownership
runner=opentofu
if [[ "$ENGINE" == terraform ]]; then runner=terraform; fi
controller="iacstack-controller:$VERSION"
candidate_runner="iacstack-runner-$runner:$VERSION"
# Verify the immutable OCI config before and after the tag-based Kind import.
# A tag is only a local transport name; it is never proof of package identity.
oci_config_digest() {
  python3 - "$1" <<'PY'
import hashlib, json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
def blob(descriptor):
    digest = descriptor["digest"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise SystemExit("Invalid OCI digest")
    data = (root / "blobs/sha256" / digest[7:]).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest[7:]:
        raise SystemExit("OCI blob hash mismatch")
    return data
index = json.loads((root / "index.json").read_text())
if len(index["manifests"]) != 1:
    raise SystemExit("Expected one accepted OCI root")
item = json.loads(blob(index["manifests"][0]))
while "manifests" in item:
    selected = [d for d in item["manifests"] if d.get("platform", {}).get("os") == "linux"
                and d.get("platform", {}).get("architecture") == "amd64"]
    if len(selected) != 1:
        raise SystemExit("Expected exactly one linux/amd64 image")
    item = json.loads(blob(selected[0]))
config = json.loads(blob(item["config"]))
if config.get("os") != "linux" or config.get("architecture") != "amd64":
    raise SystemExit("Unexpected candidate platform")
for layer in item["layers"]:
    blob(layer)
print(item["config"]["digest"])
PY
}
verify_saved_config() {
  python3 - "$1" <<'PY'
import gzip, hashlib, json, pathlib, sys, tarfile
def content_hash(stream):
    h = hashlib.sha256()
    header = stream.read(2)
    stream.seek(0)
    if header == b"\x1f\x8b":
        stream = gzip.GzipFile(fileobj=stream)
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return "sha256:" + h.hexdigest()
with tarfile.open(sys.argv[1]) as archive:
    names = archive.getnames()
    if len(names) != len(set(names)):
        raise SystemExit("Duplicate DockerSave member")
    def member(name):
        path = pathlib.PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise SystemExit("Unsafe DockerSave path")
        item = archive.getmember(name)
        if not item.isfile():
            raise SystemExit("DockerSave payload must be a regular file")
        return archive.extractfile(item)
    images = json.load(member("manifest.json"))
    if len(images) != 1:
        raise SystemExit("Expected one saved image")
    raw = member(images[0]["Config"]).read()
    config = json.loads(raw)
    layers = images[0]["Layers"]
    expected = config["rootfs"]["diff_ids"]
    if len(layers) != len(expected):
        raise SystemExit("DockerSave layer count mismatch")
    if any(content_hash(member(name)) != want for name, want in zip(layers, expected)):
        raise SystemExit("DockerSave rootfs layer hash mismatch")
    print("sha256:" + hashlib.sha256(raw).hexdigest())
PY
}
controller_config="$(oci_config_digest "$BUNDLE/controller")"
runner_config="$(oci_config_digest "$BUNDLE/runner-$runner")"
# Docker 29 may expose a manifest identity in inspect.Id. Read actual saved
# config/layer bytes instead; keep that identity distinct from manifest digests.
docker image save --output "$work/controller-import.tar" "$controller"
docker image save --output "$work/runner-import.tar" "$candidate_runner"
[[ "$(verify_saved_config "$work/controller-import.tar")" == "$controller_config" ]]
[[ "$(verify_saved_config "$work/runner-import.tar")" == "$runner_config" ]]
kind load docker-image --name "$cluster" "$controller" "$candidate_runner"
[[ "$(docker exec "$node" crictl inspecti -o json "docker.io/library/$controller" | jq -er .status.id)" == "$controller_config" ]]
[[ "$(docker exec "$node" crictl inspecti -o json "docker.io/library/$candidate_runner" | jq -er .status.id)" == "$runner_config" ]]
echo "Imported OCI configs: controller=$controller_config; runner=$runner_config" >> "$GITHUB_STEP_SUMMARY"
example="$work/quickstart"
cp -R website/static/examples/quickstart "$example"
# Use the candidate's current aliases and pinnedReference contract unchanged.
grep -Fxq '        executionBinding: execution-binding' "$example/controller-config.yaml"
grep -Fxq '        executionResult: execution-result' "$example/controller-config.yaml"
helm upgrade --install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.20 -n argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
chart="$BUNDLE/iacstack-controller-${VERSION#v}.tgz"
ns=platform-system
render_workflow() {
  kubectl kustomize "$example" |
    sed -e "s|iacstack-runner-opentofu:local|$1|" -e "s|value: tofu|value: $ENGINE|" |
    kubectl apply -f -
}
install_chart() {
  local mode="$1" path="$2" image_repo="$3" tag="$4" pull_policy="$5" digest="${6:-}"
  helm "$mode" iacstack-controller "$path" -n "$ns" --create-namespace \
    -f "$example/controller-config.yaml" --set-string "image.repository=$image_repo" \
    --set-string "image.tag=$tag" --set-string "image.digest=$digest" \
    --set "image.pullPolicy=$pull_policy" --wait --timeout 5m
}
wait_crds() {
  kubectl wait --for=condition=Established crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io --timeout=120s
}
wait_candidate_crds() {
  wait_crds
  kubectl wait --for=condition=Established crd/iacstackreconcilerequests.iacstack.io \
    crd/iacstackrunrequests.iacstack.io --timeout=120s
}
create_stack() {
  # The published quickstart resolves its first version as a branch, not a SHA.
  local source_branch=test/release-homologation remote_pin
  remote_pin="$(git -c credential.helper= ls-remote --exit-code \
    https://github.com/iacstack/iac-stack-controller.git "refs/heads/$source_branch")" || return 1
  [[ "$remote_pin" == "$ref"$'\t'"refs/heads/$source_branch" ]] || {
    echo "Quickstart source branch differs from the frozen candidate" >&2; return 1;
  }
  # Set the long interval in the first generation. A second spec write can
  # supersede the initial apply and make the visible result NoChanges.
  sed -e "s|version: main$|version: $source_branch|" \
    -e '/^spec:$/a\  reconciliation:\n    driftCheckInterval: 24h' \
    "$example/stack.yaml" | kubectl apply -f -
  wait_result 0
  [[ "$(stack | jq -er .status.resolvedSource.reference)" == "$ref" ]] || {
    echo "Initial execution did not report the expected pinned source" >&2; return 1;
  }
  assert_no_state_lock || { echo "Initial backend state lock was not released" >&2; return 1; }
  [[ "$(configmap | jq -er .data.message)" == "Hello from IaCStack" ]] || {
    echo "Initial application did not write the expected ConfigMap" >&2; return 1;
  }
}
wait_result() {
  local after="$1" now=$((SECONDS+300))
  while (( SECONDS < now )); do
    if stack | jq -e --argjson after "$after" '.status.execution |
      (.sequence // 0) > $after and .finishedAt != null and .result == "Ready" and .reason == "Verified"' >/dev/null; then
      return 0
    fi
    sleep 4
  done
  printf 'Expected a finished Ready/Verified execution with sequence > %s\n' "$after" >&2
  return 1
}
configmap() { kubectl -n iacstack-quickstart get configmap hello-stack -o json; }
stack() { kubectl -n "$ns" get iacstack hello-stack -o json; }
legacy_definition() {
  # v0.5 adds this API default; normalize only its equivalent Continuous value.
  stack | jq -cSe '.spec | if (.reconciliation.mode == null or .reconciliation.mode == "Continuous")
    then del(.reconciliation.mode) else error("Legacy fixture changed execution mode") end'
}
crd_identities() {
  kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackreconcilerequests.iacstack.io -o json |
    jq -cS '[.items[] | {name:.metadata.name, uid:.metadata.uid}] | sort_by(.name)' | sha256sum
}
assert_helm_crd_ownership() {
  local crd
  for crd in iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackreconcilerequests.iacstack.io; do
    kubectl get crd "$crd" -o json --show-managed-fields |
      jq -e 'any(.metadata.managedFields[];
        .manager=="helm" and (.operation=="Apply" or .operation=="Update") and (.fieldsV1["f:spec"] | has("f:versions")))' >/dev/null
  done
}
state_metadata() {
  local name
  name="tfstate-default-hello-stack"
  # Compare identity and payload hash without emitting the state, even on failure.
  kubectl -n iacstack-quickstart get secret "$name" -o json |
    jq -cSe '{uid:.metadata.uid,data:.data}' | sha256sum
}
get_state_uid() {
  kubectl -n iacstack-quickstart get secret tfstate-default-hello-stack -o jsonpath='{.metadata.uid}'
}
assert_no_state_lock() {
  # Both Kubernetes backends unlock by clearing holderIdentity and lock-info;
  # the Lease object normally persists. This test must reject a held lock.
  kubectl -n iacstack-quickstart get leases -o json |
    jq -e 'all(.items[] | select(.metadata.name | startswith("lock-tfstate-"));
      (.spec.holderIdentity == null) and
      ((.metadata.annotations // {}) | has("app.terraform.io/lock-info") | not))' >/dev/null
}
check_runner_pod() {
  local img="$1" deadline=$((SECONDS+90)) wf
  wf="$(stack | jq -er .status.execution.workflow)" || return 1
  while (( SECONDS < deadline )); do
    if kubectl -n argo-workflows get pods -l "workflows.argoproj.io/workflow=$wf" -o json |
    jq -e --arg img "$img" 'any(.items[]; . as $pod | any(.spec.containers[]; .image==$img and (.name as $n | any($pod.status.containerStatuses[]?; .name==$n and ((.imageID // "")|length)>0 and .state.terminated.exitCode==0))))' >/dev/null; then
      return 0
    fi
    sleep 2
  done
  return 1
}
check_controller_pod() {
  local expected_config="${1:-$controller_config}" deployment config rs uid revision selector
  local image_proof rs_uid
  kubectl -n "$ns" rollout status deployment/iacstack-controller --timeout=180s || return 1
  deployment="$(kubectl -n "$ns" get deployment iacstack-controller -o json)" || return 1
  jq -e --arg image "$controller" '
    (.metadata.uid | type == "string" and length > 0) and
    (.metadata.generation | type == "number" and . > 0) and
    .status.observedGeneration == .metadata.generation and
    .spec.replicas == 2 and .status.readyReplicas == 2 and .status.updatedReplicas == 2 and
    ([.spec.template.spec.containers[] | select(.name == "controller" and .image == $image)] | length == 1)
  ' <<<"$deployment" >/dev/null || return 1
  uid="$(jq -er .metadata.uid <<<"$deployment")" || return 1
  revision="$(jq -er '.metadata.annotations["deployment.kubernetes.io/revision"]' <<<"$deployment")" || return 1
  config="$(jq -er '.spec.template.spec.volumes[] | select(.name=="controller-config") | .configMap.name' <<<"$deployment")" || return 1
  kubectl -n "$ns" get configmap "$config" -o json |
    jq -er '.data["controller-config.yaml"]' |
    grep -Eq '^  watchAllNamespaces: true$' || return 1
  rs="$(kubectl -n "$ns" get replicasets -o json | jq -ce --arg uid "$uid" --arg revision "$revision" \
    --arg image "$controller" --arg config "$config" '
    [.items[] | select(.metadata.deletionTimestamp == null and
      any(.metadata.ownerReferences[]?; .kind == "Deployment" and .controller == true and .uid == $uid) and
      .metadata.annotations["deployment.kubernetes.io/revision"] == $revision and
      .spec.replicas == 2 and .status.readyReplicas == 2 and
      any(.spec.template.spec.containers[]; .name == "controller" and .image == $image) and
      any(.spec.template.spec.volumes[]; .name == "controller-config" and .configMap.name == $config))] |
    select(length == 1) | .[0]')" || return 1
  rs_uid="$(jq -er '.metadata.uid | select(type == "string" and length > 0)' <<<"$rs")" || return 1
  selector="$(jq -ce '.spec.selector.matchLabels | select(type == "object" and length > 0)' <<<"$rs")" || return 1
  image_proof="$(docker exec "$node" crictl inspecti -o json "$controller")" || return 1
  jq -e --arg expected "$expected_config" '.status.id == $expected' <<<"$image_proof" >/dev/null || return 1
  kubectl -n "$ns" get pods -o json | jq -e --arg uid "$rs_uid" --arg image "$controller" \
    --arg config "$config" --argjson selector "$selector" --argjson proof "$image_proof" '
    [.items[] | select(.metadata.deletionTimestamp == null and
      any(.metadata.ownerReferences[]?; .kind == "ReplicaSet" and .controller == true and .uid == $uid))] |
    length == 2 and (map(.metadata.uid) | unique | length) == 2 and all(.[]; . as $pod |
      (.metadata.uid | type == "string" and length > 0) and
      all($selector | to_entries[]; $pod.metadata.labels[.key] == .value) and
      .status.phase == "Running" and any(.status.conditions[]?; .type == "Ready" and .status == "True") and
      any(.spec.volumes[]; .name == "controller-config" and .configMap.name == $config) and
      ([.spec.containers[] | select(.name == "controller" and .image == $image)] | length == 1) and
      any(.status.containerStatuses[]?; select(.name == "controller" and .ready == true) |
        (.imageID | sub("^(docker-pullable|docker|containerd)://"; "")) as $id |
        $id == $proof.status.id or any($proof.status.repoDigests[]?; . == $id)))' >/dev/null
}

check_scoped_request_and_fleet() {
  local slot=hello-stack account=acceptance-operator config="$work/operator-kubeconfig"
  local kubernetes_uid request_uid seq deadline token image_cli="$work/iacstack"
  kubernetes_uid="$(stack | jq -er .metadata.uid)"
  seq="$(stack | jq -er .status.execution.sequence)"

  # Keep only the service account permissions a namespaced operator requires.
  kubectl -n "$ns" create -f - <<EOF
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: $slot
spec:
  stackUID: $kubernetes_uid
  sequence: 0
EOF
  request_uid="$(kubectl -n "$ns" get iacstackreconcilerequest "$slot" -o jsonpath='{.metadata.uid}')"
  kubectl -n "$ns" create serviceaccount "$account"
  kubectl -n "$ns" create role acceptance-request --verb=get,patch \
    --resource=iacstackreconcilerequests.iacstack.io --resource-name="$slot"
  kubectl -n "$ns" create role acceptance-fleet --verb=list --resource=iacstacks.iacstack.io
  kubectl -n "$ns" create role acceptance-status --verb=get --resource=iacstacks.iacstack.io --resource-name="$slot"
  kubectl -n "$ns" create rolebinding acceptance-status --role=acceptance-status --serviceaccount="$ns:$account"
  kubectl -n "$ns" create rolebinding acceptance-request --role=acceptance-request --serviceaccount="$ns:$account"
  kubectl -n "$ns" create rolebinding acceptance-fleet --role=acceptance-fleet --serviceaccount="$ns:$account"
  (umask 077; kubectl config view --raw --minify -o json | jq 'del(.users)' >"$config")
  token="$(kubectl -n "$ns" create token "$account")"
  kubectl --kubeconfig "$config" config set-credentials "$account" --token="$token" >/dev/null
  unset token
  kubectl --kubeconfig "$config" config set-context --current --user="$account" --namespace="$ns" >/dev/null

  # Query server authorization and fail closed on errors, not just broad denial.
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i patch "iacstackreconcilerequests.iacstack.io/$slot" || true)" == yes ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i patch "iacstackreconcilerequests.iacstack.io/other" || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i patch "iacstacks.iacstack.io/$slot" || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i create iacstackapprovals.iacstack.io || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i get workflows.argoproj.io || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" auth can-i list iacstacks.iacstack.io --all-namespaces || true)" == no ]]
  kubectl --kubeconfig "$config" -n "$ns" patch iacstackreconcilerequest "$slot" \
    --type=merge -p '{"spec":{"sequence":1}}'

  deadline=$((SECONDS+300))
  until stack | jq -e --arg uid "$request_uid" --argjson previous "$seq" '
    .status as $s | ($s.lastReconcileRequest.uid == $uid and $s.lastReconcileRequest.sequence == 1)
    and $s.execution.sequence > $previous and $s.execution.finishedAt != null
    and $s.execution.trigger == "OnDemand" and $s.execution.result == "Ready"
    and $s.lastReconcileRequest.workflow == $s.execution.workflow
  ' >/dev/null; do
    if (( SECONDS >= deadline )); then
      echo "Scoped request did not complete" >&2
      return 1
    fi
    sleep 4
  done

  # Test the actual CLI shipped in the accepted runner, not go run from source.
  cli_container="$(docker create "$candidate_runner")"
  docker cp "$cli_container:/usr/local/bin/iacstack" "$image_cli"
  docker rm "$cli_container" >/dev/null
  cli_container=""
  chmod +x "$image_cli"
  KUBECONFIG="$config" "$image_cli" kubectl list --state ready -o json |
    jq -e --arg ns "$ns" --arg name "$slot" '
      length == 1 and .[0].namespace == $ns and .[0].name == $name and
      .[0].state == "ready" and .[0].conditionCurrent == true and
      (.[0].workflow.name | length) > 0
    ' >/dev/null
  KUBECONFIG="$config" "$image_cli" kubectl status "$slot" -n "$ns" -o json |
    jq -e --arg ns "$ns" --arg name "$slot" --arg uid "$request_uid" '
      .namespace == $ns and .name == $name and .state == "ready" and
      .requestReadStatus == "Found" and .request.state == "Accepted" and
      .request.uid == $uid and .request.sequence == 1 and
      ((.observedAt | type) == "string") and (has("derivedRequest") | not)
    ' >/dev/null
  echo "Scoped on-demand request and packaged fleet/status CLI without Argo read: PASS" >> "$GITHUB_STEP_SUMMARY"
}
approval_stack() { kubectl -n "$ns" get iacstack compose-manual -o json; }
approval_workflow() { kubectl -n argo-workflows get workflow "$approval_wf" -o json; }

register_native_approval_fixture() {
  local base="$GITHUB_WORKSPACE/published/examples/composable-pipeline"
  local compose="$work/compose"
  cp -R "$base" "$compose"
  sed -i "s/^IAC_ENGINE=tofu$/IAC_ENGINE=$ENGINE/" "$compose/settings.env"
  # Register only the released manual integration and preserve it bit-for-bit
  # across the controller upgrade; the active Workflow uses the old runner.
  sed -n '/^- name: compose-manual$/,/^- name: compose-opa$/{ /^- name: compose-opa$/d; s/^/  /; p; }' \
    "$compose/controller-values.yaml" >> "$example/controller-config.yaml"
  grep -q '^  - name: compose-manual$' "$example/controller-config.yaml"
}
apply_native_workflow() {
  local compose="$work/compose"
  kubectl kustomize "$compose" |
    sed "s|iacstack-runner-opentofu:compose-dev|$baseline_runner|g" |
    kubectl apply -f -
}

wait_at_native_gate() {
  local deadline=$((SECONDS+300)) running
  while (( SECONDS < deadline )); do
    running="$(approval_stack)"
    approval_wf="$(jq -r '.status.execution.workflow // empty' <<<"$running")"
    if [[ -n "$approval_wf" ]] &&
      jq -e '.status.execution | .phase == "Waiting" and .finishedAt == null' <<<"$running" >/dev/null &&
      approval_workflow | jq -e '
        [.status.nodes[]? | select(.type=="Suspend" and .displayName=="approval" and .phase=="Running")] | length == 1
      ' >/dev/null; then
      return 0
    fi
    sleep 3
  done
  echo "Published native approval did not reach a live suspend gate" >&2
  return 1
}

native_gate_snapshot() {
  local stack_json workflow_json
  stack_json="$(approval_stack)"
  workflow_json="$(approval_workflow)"
  jq -cSe -n --argjson stack "$stack_json" --argjson wf "$workflow_json" '
    [$wf.status.nodes[]? | select(.type=="Suspend" and .displayName=="approval" and .phase=="Running")] as $g |
    select($g | length == 1) |
    select($stack.status.execution.phase=="Waiting" and $stack.status.execution.finishedAt==null) |
    select($stack.status.execution.workflow == $wf.metadata.name and $stack.status.execution.workflowUID == $wf.metadata.uid) |
    [$wf.status.nodes[]? | select(.displayName == "plan" and .phase == "Succeeded") |
      .outputs.parameters[]? | select(.name == "plan-token") | .value] as $plan |
    select($plan | length == 1) | select($plan[0] | type == "string" and length > 0) |
    {stackUID:$stack.metadata.uid, wfUID:$wf.metadata.uid, wf:$wf.metadata.name, node:$g[0].id,
      seq:$stack.status.execution.sequence, start:$g[0].startedAt, planID:$plan[0], workflowSpec:$wf.spec}
  ' | sha256sum
}

reject_native_gate() {
  local version argo="$work/argo" deadline=$((SECONDS+300)) app
  app="$(helm list -n argo-workflows --filter '^argo-workflows$' -o json |
    jq -er '.[0].app_version | select(test("^v?[0-9]+[.][0-9]+[.][0-9]+$"))')"
  version="v${app#v}"
  curl -fsSL --retry 3 "https://github.com/argoproj/argo-workflows/releases/download/$version/argo-linux-amd64.gz" |
    gzip -dc > "$argo"
  chmod +x "$argo"
  "$argo" -n argo-workflows node set "$approval_wf" --node-field-selector displayName=approval \
    --output-parameter approval=Reject --phase Succeeded
  # The already-reviewed gate must take the rejection branch on the same Workflow.
  while (( SECONDS < deadline )); do
    if approval_stack | jq -e --arg wf "$approval_wf" --argjson seq "$approval_seq" '
      .status.execution | .workflow==$wf and .sequence==$seq and .finishedAt!=null and .result=="ReconcileBlocked"
    ' >/dev/null; then
      [[ "$(approval_workflow | jq -er '[.status.nodes[]? | select(.displayName=="approval") |
         .outputs.parameters[]? | select(.name=="approval") | .value] | select(length==1) | .[0]')" == Reject ]]
      [[ -z "$(kubectl -n iacstack-quickstart get configmap compose-manual --ignore-not-found -o name)" ]]
      approval_workflow | jq -e '
        .status.phase == "Succeeded" and
        any(.status.nodes[]?; .displayName == "apply-approved" and (.phase == "Skipped" or .phase == "Omitted")) and
        all(.status.nodes[]? | select(.displayName == "authorize" or .displayName == "apply");
          .phase == "Skipped" or .phase == "Omitted")' >/dev/null
      echo "In-flight published native Argo approval preserved and rejected without Apply: PASS" >> "$GITHUB_STEP_SUMMARY"
      return 0
    fi
    sleep 3
  done
  echo "Native gate did not finish as an explicit rejection" >&2
  return 1
}


if [[ "$MODE" == install ]]; then
  install_chart install "$chart" iacstack-controller "$VERSION" Never
  wait_candidate_crds
  render_workflow "$candidate_runner"
  create_stack
  check_controller_pod || { echo "Candidate controller image did not report readiness" >&2; exit 1; }
  check_runner_pod "$candidate_runner" || { echo "Candidate runner image did not finish successfully" >&2; exit 1; }
  state_metadata >/dev/null
  assert_no_state_lock || { echo "Backend state lock was not released" >&2; exit 1; }
  check_scoped_request_and_fleet
  assert_no_state_lock
  echo "Packaged fresh install with modern output aliases, controller, runner, resource and state: PASS" >> "$GITHUB_STEP_SUMMARY"
else
  base_chart=oci://ghcr.io/iacstack/charts/iacstack-controller
  [[ "$(git -C "$GITHUB_WORKSPACE/published" rev-parse HEAD)" == "$(jq -er .source_sha "$baseline")" ]]
  [[ "$(git -C "$GITHUB_WORKSPACE/published" rev-parse 'HEAD^{tree}')" == "$(jq -er .source_tree "$baseline")" ]]
  pull_evidence="$(helm pull "$base_chart" --version 0.4.0 --destination "$work" 2>&1)"
  grep -Fxq "Digest: $(jq -er '.artifacts["iacstack/charts/iacstack-controller"].digest' "$baseline")" <<<"$pull_evidence"
  echo "$(jq -er '.artifacts["iacstack/charts/iacstack-controller"].chart_archive_sha256' "$baseline")  $work/iacstack-controller-0.4.0.tgz" | sha256sum -c
  helm show chart "$work/iacstack-controller-0.4.0.tgz" | grep -Fxq 'version: 0.4.0'
  baseline_controller_digest="$(jq -er '.artifacts["iacstack/iacstack-controller"].digest' "$baseline")"
  baseline_controller="ghcr.io/iacstack/iacstack-controller@$baseline_controller_digest"
  baseline_controller_config="$(jq -er '.artifacts["iacstack/iacstack-controller"].linux_amd64_config' "$baseline")"
  baseline_runner="ghcr.io/iacstack/iacstack-runner-$runner@$(jq -er --arg key "iacstack/iacstack-runner-$runner" '.artifacts[$key].digest' "$baseline")"
  register_native_approval_fixture
  install_chart install "$work/iacstack-controller-0.4.0.tgz" ghcr.io/iacstack/iacstack-controller v0.4.0 IfNotPresent "$baseline_controller_digest"
  wait_crds
  kubectl wait --for=condition=Established crd/iacstackreconcilerequests.iacstack.io --timeout=120s
  render_workflow "$baseline_runner"
  apply_native_workflow
  create_stack
  check_runner_pod "$baseline_runner"
  stack_uid="$(stack | jq -er .metadata.uid)"
  cm_uid="$(configmap | jq -er .metadata.uid)"
  state_before="$(state_metadata)"
  crds_before="$(crd_identities)"
  backend_before="$(stack | jq -cS '.status.resolvedSource.binding')"
  spec_before="$(legacy_definition)"
  check_controller_saved="$controller"
  controller="$baseline_controller"
  check_controller_pod "$baseline_controller_config"
  controller="$check_controller_saved"
  kubectl apply -f "$work/compose/manual/stack.yaml"
  wait_at_native_gate
  approval_seq="$(approval_stack | jq -er .status.execution.sequence)"
  pending_before="$(native_gate_snapshot)"
  # This disposable fixture is Helm-owned. Do not take fields from another manager
  # or delete/recreate a CRD. Verify the existing owner and dry-run the exact apply.
  assert_helm_crd_ownership
  helm show crds "$chart" > "$work/candidate-crds.yaml"
  kubectl apply --server-side --field-manager=helm --dry-run=server -f "$work/candidate-crds.yaml"
  kubectl apply --server-side --field-manager=helm -f "$work/candidate-crds.yaml"
  wait_candidate_crds
  request_crd_uid="$(kubectl get crd iacstackrunrequests.iacstack.io -o jsonpath='{.metadata.uid}')"
  render_workflow "$candidate_runner"
  install_chart upgrade "$chart" iacstack-controller "$VERSION" Never
  wait_candidate_crds
  check_controller_pod
  [[ "$(native_gate_snapshot)" == "$pending_before" ]]
  reject_native_gate
  [[ "$(crd_identities)" == "$crds_before" ]]
  assert_helm_crd_ownership
  [[ "$(stack | jq -er .metadata.uid)" == "$stack_uid" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  [[ "$(state_metadata)" == "$state_before" ]]
  [[ "$(legacy_definition)" == "$spec_before" && "$(stack | jq -cS '.status.resolvedSource.binding')" == "$backend_before" ]]
  [[ "$(stack | jq -er .spec.reconciliation.driftCheckInterval)" == 24h ]]
  [[ "$(stack | jq -er .spec.lifecycle.deletionPolicy)" == Retain ]]
  state_uid="$(get_state_uid)"
  prior_sequence="$(stack | jq -er .status.execution.sequence)"
  kubectl -n "$ns" patch iacstack hello-stack --type=merge -p '{"spec":{"inputs":{"message":"Updated after packaged upgrade"}}}'
  wait_result "$prior_sequence"
  [[ "$(configmap | jq -er .data.message)" == "Updated after packaged upgrade" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  check_runner_pod "$candidate_runner"
  [[ "$(get_state_uid)" == "$state_uid" && "$(state_metadata)" != "$state_before" ]]
  assert_no_state_lock
  check_scoped_request_and_fleet
  assert_no_state_lock
  echo "Published v0.4.0 to exact packaged $VERSION: four CRDs, stack/resource/state/backend retained, fresh reconciliation: PASS" >> "$GITHUB_STEP_SUMMARY"
  # Supported rollback is a quiescent legacy fixture, never a CRD downgrade or
  # an interruption of Apply. No v0.5-only definition/request is sent to v0.4.
  kubectl -n argo-workflows get workflows -o json |
    jq -e '(.items|length)>0 and all(.items[]; .status.phase == "Succeeded" or .status.phase == "Failed" or .status.phase == "Error")' >/dev/null
  rollback_state="$(state_metadata)"
  rollback_binding="$(stack | jq -cS '.status.resolvedSource.binding')"
  render_workflow "$baseline_runner"
  helm rollback iacstack-controller 1 -n "$ns" --wait --timeout 5m
  controller="$baseline_controller"
  check_controller_pod "$baseline_controller_config"
  wait_candidate_crds
  [[ "$(crd_identities)" == "$crds_before" && "$(kubectl get crd iacstackrunrequests.iacstack.io -o jsonpath='{.metadata.uid}')" == "$request_crd_uid" ]]
  [[ "$(stack | jq -er .metadata.uid)" == "$stack_uid" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  [[ "$(state_metadata)" == "$rollback_state" && "$(stack | jq -cS '.status.resolvedSource.binding')" == "$rollback_binding" ]]
  prior_sequence="$(stack | jq -er .status.execution.sequence)"
  kubectl -n "$ns" patch iacstack hello-stack --type=merge -p '{"spec":{"inputs":{"message":"Updated after supported rollback"}}}'
  wait_result "$prior_sequence"
  [[ "$(configmap | jq -er .data.message)" == "Updated after supported rollback" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  [[ "$(get_state_uid)" == "$state_uid" && "$(state_metadata)" != "$rollback_state" ]]
  check_runner_pod "$baseline_runner"
  assert_no_state_lock
  echo "Quiescent legacy Helm/controller rollback to pinned v0.4.0, four CRDs retained, resource/state UID retained and new real effect: PASS" >> "$GITHUB_STEP_SUMMARY"
  echo "Managed approval across upgrade: not exercised by the native Argo fixture." >> "$GITHUB_STEP_SUMMARY"
fi

echo "$ACCEPTED_MANIFEST_SHA256  $BUNDLE/manifest.json" | sha256sum -c
if [[ "$input_mode" == producer-in-job ]]; then
  bash "$(dirname -- "$input_helper")/release-bundle.sh" check
else
  bash .github/ci/release-bundle.sh check
fi

assertions_complete=true

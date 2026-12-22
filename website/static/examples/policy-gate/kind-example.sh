#!/usr/bin/env bash
# Disposable consumer setup only. The workflow and its decisions are in the static workflow-terraform.yaml / workflow-opentofu.yaml files.
set -euo pipefail
umask 077
action=${1:?Usage: kind-example.sh up|down RUN_ID [ENGINE IMAGE REVISION]}
run=${2:?Supply a fresh lowercase run ID}
[[ "$run" =~ ^[a-z0-9][a-z0-9-]{0,47}$ ]]
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=${IACSTACK_EXAMPLE_RUNS:-${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)}
if [[ -e "$root" ]]; then [[ -d "$root" && -O "$root" && ! -L "$root" ]]; else mkdir -m 700 -p "$root"; fi
root=$(cd "$root" && pwd)
[[ "$root" != "$here" && "$root" != "$here/"* ]]
dir="$root/$run"
if [[ "$action" == down ]]; then
  [[ -f "$dir/owner" && $(cat "$dir/owner") == "$run" ]]
  kind delete cluster --name "$run" --kubeconfig "$dir/kubeconfig"
  [[ -z $(docker ps -aq --filter "label=io.x-k8s.kind.cluster=$run") ]]
  printf 'Removed only owned cluster %s; local image/download cache retained.\n' "$run"
  exit
fi
[[ "$action" == up ]]
engine=${3:?Choose terraform or opentofu}
image=${4:?Supply the image built with build-runner.sh}
revision=${5:?Supply the immutable example commit SHA}
[[ ! -e "$dir" ]]
if kind get clusters | grep -Fxq "$run"; then echo 'Cluster already exists; refusing to reuse it.' >&2; exit 2; fi
mkdir -m 700 "$dir"
printf '%s\n' "$run" > "$dir/owner"
for resource in containers volumes networks; do
  case "$resource" in
    containers) docker ps -aq > "$dir/$resource-before";;
    volumes) docker volume ls -q > "$dir/$resource-before";;
    networks) docker network ls -q > "$dir/$resource-before";;
  esac
done
case "$engine" in terraform|opentofu) ;; *) echo 'Choose terraform or opentofu' >&2; exit 2;; esac
[[ "$image" =~ ^[a-zA-Z0-9._/:@-]+$ && "$revision" =~ ^[a-f0-9]{40}$ ]]
# Select the static variant. Only the configurable runner image is substituted.
sed "s|iacstack-policy-example-$engine:example|$image|" "$here/workflow-$engine.yaml" > "$dir/workflow.yaml"
cp "$here/controller-values.yaml" "$dir/controller-values.yaml"
cp "$here/stack-$engine.yaml" "$dir/stack.yaml"
curl -fsSL --retry 3 https://github.com/argoproj/argo-helm/releases/download/argo-workflows-2.0.20/argo-workflows-2.0.20.tgz -o "$dir/argo.tgz"
printf 'df3d4983a9718ab439da50073069fc952ab355a753e74888b6c5137b2e22ebf5  %s\n' "$dir/argo.tgz" | sha256sum -c -
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.4.0 --destination "$dir"
printf '926b10b06a25283ef924407649f951e6e8ddd870dcb40c4d4a7fca96fd0a00c8  %s\n' "$dir/iacstack-controller-0.4.0.tgz" | sha256sum -c -
kind create cluster --name "$run" --kubeconfig "$dir/kubeconfig" --image kindest/node:v1.35.0 --wait 180s
export KUBECONFIG="$dir/kubeconfig"
[[ $(kubectl config current-context) == "kind-$run" ]]
kubectl apply -f "$here/namespaces.yaml" -f "$here/rbac.yaml"
helm upgrade --install argo-workflows "$dir/argo.tgz" --kubeconfig "$KUBECONFIG" --kube-context "kind-$run" \
  -n argo-workflows --set singleNamespace=true --set crds.install=true --set crds.full=true \
  --set server.secure=true --set 'server.authModes[0]=client' --wait --timeout 5m
kind load docker-image "$image" --name "$run"
kubectl apply -f "$dir/workflow.yaml"
helm upgrade --install iacstack-controller "$dir/iacstack-controller-0.4.0.tgz" \
  --kubeconfig "$KUBECONFIG" --kube-context "kind-$run" -n platform-system \
  -f "$dir/controller-values.yaml" --wait --timeout 4m
kubectl wait --for=condition=Ready nodes --all --timeout=120s
mkdir -p "$dir/bin"
docker run --rm --label "iacstack.io/example-run=$run" --user 0 --entrypoint cat "$image" /usr/local/bin/iacstack > "$dir/bin/iacstack"
chmod 755 "$dir/bin/iacstack"
printf '#!/usr/bin/env bash\nexec %q kubectl "$@"\n' "$dir/bin/iacstack" > "$dir/bin/kubectl-iacstack"
chmod 755 "$dir/bin/kubectl-iacstack"
printf 'export KUBECONFIG=%q\nexport IACSTACK_EXAMPLE_DIR=%q\nexport PATH=%q:"$PATH"\n' "$KUBECONFIG" "$dir" "$dir/bin" > "$dir/use.sh"
printf 'Ready. Run: source %q\nThen inspect and apply %q\n' "$dir/use.sh" "$dir/stack.yaml"

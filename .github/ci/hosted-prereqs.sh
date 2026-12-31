#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
case "$1" in
  tools)
    sudo apt-get update
    sudo apt-get install -y skopeo
    GOBIN="$RUNNER_TEMP/release-tools" go install sigs.k8s.io/kind@v0.30.0
    echo "$RUNNER_TEMP/release-tools" >> "$GITHUB_PATH"
    cd "$RUNNER_TEMP"
    case "$ARCH" in
      amd64) cpu=64bit hash=bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf ;;
      arm64) cpu=ARM64 hash=ab9d51f86e6a5fb936f605faff6b593ac51bc378fff4d3e8b9d58358b9c367c3 ;;
      *) exit 1 ;;
    esac
    curl -fsSL --retry 3 "https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-$cpu.tar.gz" -o trivy.tar.gz
    echo "$hash  trivy.tar.gz" | sha256sum -c -
    tar -xzf trivy.tar.gz -C release-tools trivy
    ;;
  fixtures|package-fixtures)
    curl -fsSL --retry 3 https://github.com/argoproj/argo-helm/releases/download/argo-workflows-2.0.20/argo-workflows-2.0.20.tgz -o "$RUNNER_TEMP/argo.tgz"
    curl -fsSL --retry 3 https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml -o "$RUNNER_TEMP/tekton.yaml"
    if [[ "$1" == fixtures && "$ARCH" == amd64 ]]; then
      helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.5 --destination "$RUNNER_TEMP" 2>&1 |
        grep -Fx 'Digest: sha256:947da99b840222c59f6d3004ccea155224d11525458e046eee670fa6af04de23'
      while read -r name digest; do
        ref="ghcr.io/iacstack/iacstack-$name@sha256:$digest"
        docker pull --platform linux/amd64 "$ref"
        docker inspect "$ref" | jq -e '.[0].Config.Labels |
          .["org.opencontainers.image.revision"] == "3234ab12ce710f58af09a306e59cb2697152bfac" and
          .["org.opencontainers.image.version"] == "v0.8.5"'
        docker tag "$ref" "iacstack-$name:v0.8.5"
      done <<'PINS'
controller 727441c925c7c8a6c0b2adb2643c34f81769977e02cadc29d316f88b561f92e5
runner-terraform 75dba0271cdd6c5213f84b4d6101a4c389adda82be7e1c24948ea5881042decf
runner-opentofu f4659b9658e9df58b333130a25ef4a8676ebf6aa68c7784d295dec7c3d95c031
PINS
    fi
    ;;
  chart)
    registry=$(docker run --rm -d -p 127.0.0.1::5000 registry:2)
    trap 'docker rm -f --volumes "$registry" >/dev/null' EXIT
    port=$(docker port "$registry" 5000/tcp | cut -d: -f2)
    curl -fsS --retry 5 --retry-connrefused "http://127.0.0.1:$port/v2/" >/dev/null
    helm push "$2" "oci://127.0.0.1:$port/charts" --plain-http
    oras cp --from-plain-http --to-oci-layout "127.0.0.1:$port/charts/iacstack-controller:${VERSION#v}" "$3/chart:${VERSION#v}"
    ;;
  *) exit 1 ;;
esac

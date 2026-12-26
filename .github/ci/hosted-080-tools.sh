#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd "$RUNNER_TEMP"
mkdir -p release-tools
curl -fsSL --retry 3 -o oras.tar.gz https://github.com/oras-project/oras/releases/download/v1.2.3/oras_1.2.3_linux_amd64.tar.gz
echo 'b4efc97a91f471f323f193ea4b4d63d8ff443ca3aab514151a30751330852827  oras.tar.gz' | sha256sum -c -
tar -xzf oras.tar.gz -C release-tools oras
if [[ "$GITHUB_JOB" == package ]]; then
  curl -fsSL --retry 3 -o trivy.tar.gz https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-64bit.tar.gz
  echo 'bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf  trivy.tar.gz' | sha256sum -c -
  tar -xzf trivy.tar.gz -C release-tools trivy
fi
echo "$RUNNER_TEMP/release-tools" >> "$GITHUB_PATH"
helm version
docker buildx version

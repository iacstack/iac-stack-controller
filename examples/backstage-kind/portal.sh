#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
dir=$(dirname "$0")
image=iacstack-kind-portal:0.3.0
if [[ $(kubectl config current-context) != kind-iacstack-backstage ]]; then
  echo "Select the dedicated kind-iacstack-backstage context first." >&2
  exit 1
fi
if [[ ! -f "${1:-}/registry.yaml" ]]; then
  echo "Pass the directory prepared by catalog.py." >&2
  exit 2
fi
# The password and optional token stay out of argv, Git and image layers.
read -rs -p "New local password for squad@example.org (12+ characters): " password
echo
[[ ${#password} -ge 12 && ${#password} -le 72 ]] || { echo "Use 12–72 characters." >&2; exit 1; }
docker build --provenance=false -t "$image" "$dir/portal"
kind load docker-image "$image" --name iacstack-backstage
kubectl create namespace backstage
kubectl -n backstage create configmap registry --from-file="$1/registry.yaml" --from-file="$dir/portal/app-config.yaml"

printf '%s' "$password" | docker run --rm -i "$image" node -e '
  const password = require("node:fs").readFileSync(0, "utf8");
  const bcrypt = require("bcryptjs");
  if (bcrypt.truncates(password)) throw Error("Use at most 72 bytes");
  console.log("PASSWORD_HASH=" + bcrypt.hashSync(password, 12));
  console.log("SESSION_SECRET=" + require("node:crypto").randomBytes(32).toString("hex"));
  console.log("OIDC_SECRET=" + require("node:crypto").randomBytes(32).toString("hex"));
' | kubectl -n backstage create secret generic login --from-env-file=/dev/stdin
unset password

read -rs -p "GitHub token for this sandbox only (Enter for preview only): " token
echo
if [[ -n "$token" ]]; then
  printf 'token=%s\n' "$token" | kubectl -n backstage create secret generic github --from-env-file=/dev/stdin
fi
unset token
kubectl apply -f "$dir/backstage.yaml"
kubectl -n backstage rollout status deployment/backstage --timeout=5m
kubectl -n backstage port-forward deployment/backstage 3000 5556 7007

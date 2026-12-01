#!/usr/bin/env bash
set -euo pipefail

intent="$(iacstack intent read)"
slot="$(jq -er .intent.stack <<<"$intent")"
mode="$(jq -er .intent.operation <<<"$intent")"
repo="$(jq -er .intent.sourceRef.repository <<<"$intent")"
binding="kind:e2e-target/$slot"
[[ "$repo" == git://fixture-git.argo-workflows.svc.cluster.local/fixture ]]
case "$1" in
  identify)
    revision="$(git ls-remote "$repo" HEAD | cut -f1)"
    iacstack resolve --reference "$revision" --binding "$binding"
    printf '%s\n' "$revision" > /tmp/revision
    ;;
  request)
    iacstack authorization request --token local-change
    ;;
  mutate)
    engine="${IACSTACK_E2E_ENGINE:?}"
    case "$engine" in tofu|terraform) ;; *) exit 2 ;; esac
    : > /tmp/execution-state
    if [[ "$(kubectl -n e2e-target get cm "control-$slot" -o jsonpath='{.data.mode}')" == fail ]]; then
      echo 'Falha intencional do executor de teste.' >&2
      exit 1
    fi
    git init -q /tmp/source
    git -C /tmp/source fetch -q --depth=1 -- "$repo" "$REVISION"
    git -C /tmp/source checkout -q --detach FETCH_HEAD
    [[ "$(git -C /tmp/source rev-parse HEAD)" == "$REVISION" ]]
    cd /tmp/source/simulator
    TF_DATA_DIR="$(mktemp -d /tmp/iacstack-tf-data.XXXXXX)"
    export TF_DATA_DIR
    trap 'rm -rf -- "$TF_DATA_DIR"' EXIT
    "$engine" init -input=false -no-color -backend-config=namespace=e2e-state "-backend-config=secret_suffix=$slot"
    export TF_VAR_slot="$slot" TF_VAR_namespace=e2e-target
    TF_VAR_cidr="$(jq -er .intent.inputs.cidr <<<"$intent")"
    TF_VAR_second="$(jq -er '.intent.inputs.second // "false"' <<<"$intent")"
    export TF_VAR_cidr TF_VAR_second
    args=()
    if [[ "$mode" == destroy ]]; then args+=(-destroy); fi
    status=0
    "$engine" plan -input=false -no-color -detailed-exitcode -out=/tmp/change.plan "${args[@]}" || status=$?
    if [[ "$status" == 0 && "$mode" == apply && "$REQUIRES_CLAIM" != true ]]; then
      iacstack result --outcome NoChanges
      exit 0
    fi
    [[ "$status" == 0 || "$status" == 2 ]]
    if "$engine" show -json /tmp/change.plan | jq -e 'any(.resource_drift[]?; .change.actions != ["no-op"])' >/dev/null; then
      iacstack progress --phase Running --drift-detected=true
    fi
    if [[ "$REQUIRES_CLAIM" == true ]]; then
      iacstack authorization claim --token local-change
    fi
    # O teste mantém o Pod vivo neste ponto para observar uma execução em andamento.
    while [[ "$(kubectl -n e2e-target get cm "control-$slot" -o jsonpath='{.data.mode}')" == hold ]]; do
      sleep 1
    done
    "$engine" apply -input=false -no-color /tmp/change.plan
    "$engine" plan -input=false -no-color -detailed-exitcode "${args[@]}"
    iacstack result --outcome Verified
    ;;
esac

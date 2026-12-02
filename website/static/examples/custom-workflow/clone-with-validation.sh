#!/usr/bin/env bash
set -euo pipefail

app_version="${1:?Usage: bash clone-with-validation.sh APP_VERSION [VALIDATOR_FILE]}"
validator="${2:-validate-message.sh}"
base="$(kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct -o json)"
entrypoint="$(jq -er '.spec.entrypoint' <<<"$base")"
image="$(jq -er --arg entrypoint "$entrypoint" '
  .spec.templates[] | select(.name == $entrypoint) | (.container.image // .script.image)
' <<<"$base")"

case "$image" in
  "ghcr.io/iacstack/iacstack-runner-opentofu:$app_version"|"ghcr.io/iacstack/iacstack-runner-terraform:$app_version") ;;
  *) printf 'The quickstart entrypoint must use an official runner image tagged %s.\n' "$app_version" >&2; exit 1 ;;
esac

jq -e --arg entrypoint "$entrypoint" --arg image "$image" --rawfile validator "$validator" '
  if any(.spec.templates[]; .name == "custom" or .name == "validate-message") then
    error("the source template already defines custom or validate-message")
  else
    {apiVersion, kind, metadata: {name: "my-direct", namespace: "argo-workflows"}, spec}
    | .spec.entrypoint = "custom"
    | .spec.templates += [
        {
          name: "custom",
          steps: [
            [{name: "validate-message", template: "validate-message"}],
            [{name: "execute", template: $entrypoint}]
          ]
        },
        {
          name: "validate-message",
          container: {
            image: $image,
            imagePullPolicy: "IfNotPresent",
            command: ["bash", "-c"],
            args: [$validator],
            env: [
              {name: "INTENT", value: "{{workflow.parameters.intent}}"},
              {name: "WORKFLOW", value: "{{workflow.name}}"}
            ]
          }
        }
      ]
  end
' <<<"$base" | kubectl create --dry-run=client -f - -o yaml

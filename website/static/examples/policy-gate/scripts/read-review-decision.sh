#!/usr/bin/env bash
# Native Argo approval: read the completed review node of this exact attempt.
set -euo pipefail
: "${WORKFLOW:?}" "${WORKFLOW_UID:?}"
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json |
  jq -er --arg uid "$WORKFLOW_UID" '
    if .metadata.uid != $uid then error("Workflow UID changed") else
      [.status.nodes[] | select(.templateName == "review" and
        .type == "Suspend" and .phase == "Succeeded")] as $reviews |
      if ($reviews | length) != 1 then error("Expected one completed review") else
        [$reviews[0].outputs.parameters[]? | select(.name == "approval") | .value] |
        if length == 1 and .[0] == "Approve" then "Approve" else "Reject" end
      end
    end' > /tmp/review-decision

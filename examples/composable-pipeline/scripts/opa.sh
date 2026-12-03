#!/bin/sh
set -eu

# Only the explicitly projected files are loaded; recursive loading through
# the ConfigMap projection can read the same policy more than once.
# Return one decision for Argo; an evaluation error stops this stage.
exec opa eval --fail --strict-builtin-errors --format=raw "$@" \
  --input /workspace/policy-input.json data.iacstack.engine.gate

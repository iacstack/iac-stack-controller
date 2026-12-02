#!/usr/bin/env bash
set -euo pipefail

max_length=80
message="$(iacstack intent get inputs.message)"
if [[ ! "$message" =~ [^[:space:]] ]] || (( ${#message} > max_length )); then
  printf 'Invalid message: use 1 to %d characters and at least one non-space character.\n' "$max_length" >&2
  exit 1
fi
printf 'Message validation passed (limit: %d).\n' "$max_length"

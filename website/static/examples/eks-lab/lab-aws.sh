#!/usr/bin/env bash
set -euo pipefail

dir=$(dirname "${BASH_SOURCE[0]}")
if [[ ! -s "$dir/rendered/aws-region" ]]; then
  printf 'Run prepare.sh before checking the lab resources.\n' >&2
  exit 2
fi
IFS= read -r region < "$dir/rendered/aws-region"
exec aws --region "$region" "$@"

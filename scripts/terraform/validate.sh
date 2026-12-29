#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
terraform init -no-color -input=false "${init_args[@]}"
if [[ "$BACKEND" == s3 && ( -n "$previous" || "$operation" == destroy ) ]]; then
  terraform state pull > /tmp/state.json
  test -s /tmp/state.json
fi
terraform validate -no-color

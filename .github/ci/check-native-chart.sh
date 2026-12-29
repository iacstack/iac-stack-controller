#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Check the packaged archive, including its default image without value overrides.
set -euo pipefail
chart=${1:?packaged chart required}
version=${2:?release tag required}
metadata=$(helm show chart "$chart")
grep -Fx "version: ${version#v}" <<< "$metadata"
grep -Fx "appVersion: $version" <<< "$metadata"
rendered=$(helm template verify "$chart")
image=$(awk '$1 == "image:" {print $2}' <<< "$rendered")
test "$image" = "\"ghcr.io/iacstack/iacstack-controller:$version\""
echo "$image"

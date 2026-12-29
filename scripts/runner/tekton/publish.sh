#!/usr/bin/env sh
# SPDX-License-Identifier: Apache-2.0
set -eu
test -f /review/secret || exit 0
umask 077
sa=/var/run/secrets/kubernetes.io/serviceaccount
printf 'Authorization: Bearer %s\n' "$(cat "$sa/token")" |
  curl -fsS --cacert "$sa/ca.crt" -H @- -H 'Content-Type: application/json' \
    --data-binary @/review/secret -o /review/receipt \
    "https://kubernetes.default.svc/api/v1/namespaces/$(cat "$sa/namespace")/secrets"

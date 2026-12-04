#!/usr/bin/env bash
# Run a selected homologation battery against a prepared EKS session.
set -euo pipefail
umask 077
cd "$(dirname -- "${BASH_SOURCE[0]}")/../.."
: "${EKS_TEST_OUTPUT_DIR:?}" "${EKS_PUBLIC_RESULTS:?}"
mkdir -p -- "$EKS_TEST_OUTPUT_DIR"
python3 -u tests/eks/suite/run.py >"$EKS_TEST_OUTPUT_DIR/suite.log" 2>&1

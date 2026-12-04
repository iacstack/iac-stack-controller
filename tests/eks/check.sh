#!/usr/bin/env bash
# Verify the EKS-only lab files without provisioning any infrastructure.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export PYTHONDONTWRITEBYTECODE=1
for script in tests/eks/*.sh; do bash -n "$script"; done
for dir in tests/eks tests/eks/iam tests/eks/adoption tests/eks/suite; do
  python3 -m unittest discover -s "$dir" -p 'test_*.py'
done
if command -v actionlint >/dev/null; then actionlint .github/workflows/eks-homologation.yml; fi
if command -v cfn-lint >/dev/null; then cfn-lint tests/eks/cluster.yaml; fi

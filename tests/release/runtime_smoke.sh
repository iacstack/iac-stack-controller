#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Execute entirely offline as the image's workflow user.
set -euo pipefail
test "$(id -u)" = 10001
test -w "$HOME"
test -s /etc/ssl/certs/ca-certificates.crt
iacstack --help
git --version
jq --version
for name in terraform tofu ansible ansible-playbook ansible-runner; do
  if command -v "$name"; then exit 1; fi
done
case "$1:$IACSTACK_TOOL" in
  runner-terraform:terraform|runner-opentofu:tofu|runner-ansible:ansible) ;;
  *) exit 1 ;;
esac
root=/tmp/attempt
runtime=/usr/share/iacstack/runtime.py
digest=$(python3 -I "$runtime" prepare "$IACSTACK_TOOL" "$root")
test "$digest" = "$(python3 -I "$runtime" verify "$IACSTACK_TOOL" "$root")"
export PATH="$root/payload/bin:$PATH"
if [[ "$1" == runner-ansible ]]; then
  test "$(command -v python)" = "$root/payload/bin/python"
  python /verify.py /inventory.json
else
  test "$(command -v "$IACSTACK_TOOL")" = "$root/payload/bin/$IACSTACK_TOOL"
  sha256sum -c /expected
  sha256sum "$root/payload/bin/$IACSTACK_TOOL"
  case "$1" in
    runner-opentofu) ! command -v terraform || exit 1 ;;
    runner-terraform) ! command -v tofu || exit 1 ;;
  esac
fi
bash /smoke.sh "$1"

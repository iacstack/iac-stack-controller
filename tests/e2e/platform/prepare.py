"""Extend only the disposable parity test source and runner in RUNNER_TEMP."""
import os
from pathlib import Path

if Path.cwd() != Path(os.environ["D"]) / "tree":
    raise RuntimeError("Expected a disposable source tree")
p = Path("tests/e2e/parity")
build = p / "build.sh"
src = build.read_text()
assert src.count("\nTF\n") == 1
build.write_text(src.replace("\nTF\n", """
output "db" { value = split(":", var.message)[0] }
output "db_list" { value = [split(":", var.message)[0]] }
output "compute" { value = { pool = try(split(":", var.message)[1], "default") } }
TF
"""))
with (p / "overlay.py").open("a") as f:
    f.write(r"""
edit("scripts/helpers/execution-context.sh",
     "^compose-[a-z][a-z0-9-]{0,29}$",
     "^(compose-[a-z][a-z0-9-]{0,29}|iacsc-[a-z0-9-]+-[a-f0-9]{20})$")
edit("scripts/apply.sh", "  iacstack result --outcome Verified --outputs-sha256",
     '''  result() {
    if jq -e '.intent.outputs | length > 0' <<<"$intent" >/dev/null; then
      "$IAC_ENGINE" output -json | iacstack result --outcome Verified --collect-outputs "$@"
    else
      iacstack result --outcome Verified "$@"
    fi
  }
  result --outputs-sha256''')
""")
    f.write(r"""
for stage in ("validate", "plan", "apply"):
    # Line numbers only. Never log the shell command, its arguments or values.
    edit("scripts/" + stage + ".sh", "set -euo pipefail",
         "set -Eeuo pipefail\ntrap 'echo fixture-trace " + stage + " $LINENO >&2' ERR")
""")

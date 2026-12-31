"""Extend the disposable pinned provider fixture before its test commit."""
import os
from pathlib import Path

if Path.cwd() != Path(os.environ["D"]) / "tree":
    raise SystemExit("Expected disposable lab sources")
p = Path("tests/e2e/parity")
group = os.environ["GROUP"]
if group == "graph":
    outputs = 'output "structured" { value = jsondecode(try(split("|", var.message)[1], "true")) }'
    probe = p / "check.py"
    src = probe.read_text()
    assert src.count('rev + ":expected.txt"') == 1
    probe.write_text(src.replace('rev + ":expected.txt"',
                      'rev + (":absent.txt" if spec["stackRef"]["name"] == "compose-unreadable" else ":expected.txt")'))
elif group == "boundary":
    # Only the last value varies. The compact map grows from 2048 to 2049
    # bytes without depending on the caller's input or envelope size limits.
    outputs = "\n".join('output "k%d" { value = "%s" }' % (i, "a" * 248) for i in range(7))
    outputs += '\noutput "k7" { value = lookup({ full = "%s", gap = "%s", restored = "%s", changed = "%s" }, var.message, "") }' % (
        "b" * 247, "x" * 248, "c" * 247, "d" * 247)
elif group == "client":
    outputs = """
output "vpc_id" { value = "local-network" }
output "subnet_id" { value = "local-subnet" }
output "security_group_ids" { value = ["group-web", "group-admin"] }
output "instance_id" { value = "local-machine" }
output "host_vars" { value = { address = "127.0.0.1", port = 80, enabled = true } }
"""
else:
    raise SystemExit("Unknown fixture group")
build = p / "build.sh"
src = build.read_text()
assert src.count("\nTF\n") == 1
build.write_text(src.replace("\nTF\n", "\n" + outputs + "\nTF\n"))

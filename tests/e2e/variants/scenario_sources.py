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

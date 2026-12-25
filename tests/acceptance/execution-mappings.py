#!/usr/bin/env python3
"""Current examples use role aliases and publish their mapped Argo names."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import yaml

ROOT = Path(__file__).resolve().parents[2]
ROLES = {"executionBinding", "executionProgress", "authorizationRequest", "executionResult", "approvalRequest"}
HISTORICAL = {"docs/design/multinamespace-controller-v0.3.0.md", "docs/design/rfc-001-validation.md"}
BASH = shutil.which("bash")
checked = []

def walk(value, path):
    if isinstance(value, dict):
        params = value.get("parameters")
        if isinstance(params, dict) and isinstance(params.get("output"), dict):
            output = params["output"]
            assert set(output) <= ROLES, (path, "non-current registry keys", set(output) - ROLES)
            assert all(isinstance(v, str) and v for v in output.values()), path
            checked.append(path)
        for child in value.values(): walk(child, path)
    elif isinstance(value, list):
        for child in value: walk(child, path)

paths = [ROOT / "README.md", ROOT / "charts/iacstack-controller/values.yaml", ROOT / "config/controller/controller-config.yaml"]
for directory in ["website/content", "website/static/examples", "docs", "examples", "labs"]:
    paths += [p for p in (ROOT / directory).rglob("*") if p.suffix in [".yaml", ".yml", ".md"]]
for path in paths:
    relative = path.relative_to(ROOT).as_posix()
    if relative in HISTORICAL or relative.startswith("docs/design/evidence/"): continue
    text = path.read_text()
    blocks = re.findall(r"^[ \t]*```(?:yaml|yml)[^\n]*\n(.*?)^[ \t]*```[ \t]*$", text, re.M | re.S) if path.suffix == ".md" else [text]
    for block in blocks:
        try: documents = list(yaml.safe_load_all(block))
        except yaml.YAMLError:
            # Incomplete illustrative fragments may omit enclosing fields, but
            # no alias registry snippet is allowed to escape the check.
            assert not re.search(r"parameters:\s*\n.*?output:", block, re.S), relative
            continue
        for value in documents: walk(value, relative)

base = ROOT / "website/static/examples/policy-gate"
values = yaml.safe_load((base / "controller-values.yaml").read_text())
for engine in ["terraform", "opentofu"]:
    workflow = yaml.safe_load((base / ("workflow-" + engine + ".yaml")).read_text())
    alias = next(w for w in values["workflows"] if w["name"] == "policy-example-" + engine)
    assert alias["templateRef"]["name"] == workflow["metadata"]["name"]
    outputs = {p["globalName"] for t in workflow["spec"]["templates"] for p in t.get("outputs", {}).get("parameters", []) if p.get("globalName")}
    assert set(alias["parameters"]["output"].values()) <= outputs
    assert alias["parameters"]["input"]["intent"] in {p["name"] for p in workflow["spec"]["arguments"]["parameters"]}
    assert not list(base.glob("*.py")), "reader bundle contains a Python renderer"

# Run the actual classification block, replacing only its private file paths.
script = (base / "scripts/evaluate-policy.sh").read_text()
start = script.index("plan_exit=")
fragment = script[start:script.index("\ndiagnostics\n", start)]
route_cases = 0
with tempfile.TemporaryDirectory(prefix="policy-route-") as directory:
    temp = Path(directory)
    code = "set -euo pipefail\n" + fragment.replace("/workspace/", "./").replace("/tmp/route", "./route")
    for metadata in ["0", "2", "99", "", None]:
        for action in ["Allow", "RequireApproval", "Deny", "Unknown", ""]:
            exit_file = temp / "plan-exit"
            if metadata is None: exit_file.unlink(missing_ok=True)
            else: exit_file.write_text(metadata)
            (temp / "decision").write_text(action)
            (temp / "route").unlink(missing_ok=True)
            result = subprocess.run([BASH, "-c", code], cwd=temp, capture_output=True, text=True)
            if metadata in ["0", "2"] and action in ["Allow", "RequireApproval", "Deny"]:
                expected = "NoChanges" if metadata == "0" and action != "Deny" else action
                assert result.returncode == 0 and (temp / "route").read_text() == expected
            else:
                assert result.returncode != 0 and not (temp / "route").exists()
            route_cases += 1
for lang in ["", ".pt-br"]:
    setup = (ROOT / ("website/content/docs/tutorials/policy-gate-setup" + lang + ".md")).read_text()
    assert "IMAGE=iacstack-policy-example-${ENGINE}:example" in setup
print(f"PASS: {route_cases} actual route-guard cases and static setup/reapply image coherence")

assert checked
print(f"PASS: {len(checked)} current registry mappings; static engine variants match their Argo outputs")

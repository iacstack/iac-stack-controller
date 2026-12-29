"""Platform kit entry point. The sibling workflow/ is the unmodified v0.8.5 kit."""
import importlib.util
import json
from pathlib import Path
import re
import sys

KIT = Path(__file__).resolve().parents[1]
STANDARD = KIT / "workflow" / "runner.py"
sys.path.insert(0, str(STANDARD.parent))
spec = importlib.util.spec_from_file_location("standard_runner", STANDARD)
standard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(standard)


def check(cfg, request, approved):
    """Match one operator-reviewed scope before checkout, including on destroy."""
    intent = request["intent"]
    source = intent["sourceRef"]
    if (cfg["preset"] != "manual-approval"
            or not re.fullmatch("[0-9a-f]{40}", cfg["scripts"]["revision"])
            or not re.fullmatch("[0-9a-f]{40}", source["version"])):
        raise ValueError("Unapproved revision or preset")
    scope = {k: intent[k] for k in ("namespace", "stack", "sourceRef", "inputs")}
    scope.update({k: cfg[k] for k in ("backend", "tool", "engine", "name", "serviceAccount")})
    if standard.encode(scope) != standard.encode(approved):
        raise ValueError("Unapproved target")
    standard.target(cfg, request)


def run(cfg, phase, checkout):
    request = json.loads(standard.cli("intent", "read"))
    check(cfg, request, json.loads((KIT / "approved.json").read_bytes()))
    standard.run(cfg, phase, checkout)

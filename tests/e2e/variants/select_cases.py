"""Select only changed scenarios or one explicitly named group."""
import json
import os
from pathlib import Path
import re
import subprocess

K4 = {"legacy_upgrade", "parents", "graph", "revision", "history", "boundary", "six_rows"}
K2 = {"events", "original", "original_tf", "teardown", "legacy", "fleet", "fleet_enabled", "client", "access", "loss", "check_queue", "readers", "limits"}
ANSIBLE = {"stages"}
here = Path(__file__).resolve().parent
available = {group for group in K4 | K2 | ANSIBLE | {"native_cli", "handover", "partial_destroy", "clean_install"} if (here / (group + ".py")).is_file()}
if group := os.getenv("GROUP"):
    if group not in available:
        raise SystemExit("Unknown group")
    selected = {group}
else:
    previous = os.environ["PREVIOUS"]
    if not re.fullmatch("[0-9a-f]{40}", previous) or previous == "0" * 40:
        raise SystemExit("Expected an existing branch")
    paths = subprocess.check_output(["git", "diff", "--name-only", "--find-renames=100%", "--diff-filter=AM", previous, "HEAD", "--",
                                     "tests/e2e/variants/"], text=True).splitlines()
    selected = available.intersection(Path(p).stem for p in paths)
    if any(Path(p).name == "variant.py" for p in paths):
        selected.update(available - {"native_cli"})
    if any(Path(p).name == "clean_setup.py" for p in paths):
        selected.add("clean_install")
    # Both profiles run the same fleet harness, including the claim checks.
    if "fleet" in selected:
        selected.add("fleet_enabled")
    if any(Path(p).name in {"claim_probe.py", "claimclock.go.in"} for p in paths):
        selected.add("handover")
cases = [dict(group=g, driver=d, binary=b) for g in sorted(selected - {"native_cli"})
         for d in ("argo", "tekton") for b in ("terraform", "tofu")
         if (g == "partial_destroy" and (d, b) != ("argo", "terraform")) or
         g in K4 or (g in K2 and (d == "argo") == (b == "terraform") and
                        (g != "original" or d == "tekton") and (g not in {"original_tf", "teardown"} or d == "argo")) or
         (g in ANSIBLE and b == "terraform")]
if "clean_install" in selected:
    cases.extend(dict(group="clean_install", driver=d, binary=b, profile=profile)
                 for d in ("argo", "tekton") for b in ("terraform", "tofu")
                 for profile in ("direct", "composition", "v2", "both"))
if "handover" in selected:
    cases.extend(dict(group="handover", driver="tekton", binary="tofu", profile=profile)
                 for profile in ("direct-switch", "v2-switch", "direct-steady", "v2-steady"))
with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
    print("native=" + str("native_cli" in selected).lower(), file=f)
    print("cases=" + json.dumps(cases, separators=(",", ":")), file=f)

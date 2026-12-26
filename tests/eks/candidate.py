"""Resolve only reviewed Controller sources from the lab checkout."""
import json
import os
from pathlib import Path
import re
import sys


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate manifest key")
    return result


def resolve(selection="", operation="test", path=Path(__file__).with_name("candidates.json")):
    data = json.loads(path.read_text(), object_pairs_hook=unique)
    active = data["active"]
    entries = data["candidates"]
    if set(data) != {"active", "candidates"} or active not in entries:
        raise ValueError("Missing active candidate or unknown manifest fields")
    for name, entry in entries.items():
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", name):
            raise ValueError("Invalid candidate name")
        if set(entry) != {"commit", "tree"} or not all(
            re.fullmatch(r"[a-f0-9]{40}", value) for value in entry.values()
        ):
            raise ValueError("Expected frozen commit and tree")
    name = selection or active
    if name not in entries or (name != active and operation not in ("down", "diagnose")):
        raise ValueError("Use the active candidate. Archived IDs are for cleanup and diagnostics only.")
    return entries[name]


WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/eks-homologation.yml"


def rendered(text, active):
    for key, field in (("EKS_CANDIDATE_SHA", "commit"), ("EKS_EXPECTED_CANDIDATE_TREE", "tree")):
        text, count = re.subn(r"^      " + key + r": '[a-f0-9]{40}'$",
                              "      " + key + ": '" + active[field] + "'", text, flags=re.M)
        if count != 1:
            raise ValueError("Missing or duplicate workflow pin: " + key)
    return text


if __name__ == "__main__":
    active = resolve()
    source = WORKFLOW.read_text()
    synced = rendered(source, active)
    if sys.argv[1:] == ["--sync"]:
        WORKFLOW.write_text(synced)
        sys.exit(0)
    if source != synced or len(sys.argv) != 1:
        sys.exit("Check candidate manifest and run python3 tests/eks/candidate.py --sync")
    if os.getenv("EKS_OPERATION") in ("up", "preflight", "test"):
        if (os.environ["EKS_CANDIDATE_SHA"], os.environ["EKS_EXPECTED_CANDIDATE_TREE"]) != (active["commit"], active["tree"]):
            sys.exit("Unexpected runtime candidate")

    pin = resolve(os.getenv("EKS_MANIFEST_ID", ""), os.getenv("EKS_OPERATION", "test"))
    print("EKS_CANDIDATE_SHA=" + pin["commit"])
    print("EKS_EXPECTED_CANDIDATE_TREE=" + pin["tree"])

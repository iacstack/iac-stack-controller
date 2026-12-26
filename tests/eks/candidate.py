"""Resolve only reviewed Controller sources from the lab checkout."""
import json
import os
from pathlib import Path
import re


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


if __name__ == "__main__":
    pin = resolve(os.getenv("EKS_MANIFEST_ID", ""), os.getenv("EKS_OPERATION", "test"))
    print("EKS_CANDIDATE_SHA=" + pin["commit"])
    print("EKS_EXPECTED_CANDIDATE_TREE=" + pin["tree"])

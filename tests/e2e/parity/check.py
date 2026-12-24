#!/usr/bin/env python3
"""Read the pinned Git object, without a token or mutable workflow."""

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess

req = json.loads(base64.b64decode(os.environ["IACSTACK_CHECK"], validate=True))
spec = req["spec"]
if (
    req["version"] != "v1"
    or spec["operation"] != "Check"
    or spec["alias"] not in {"terraform", "tofu"}
    or Path("/var/run/secrets/kubernetes.io/serviceaccount/token").exists()
):
    raise SystemExit(2)
rev = subprocess.check_output(["git", "-C", "/runner/source", "rev-parse", "HEAD"]).decode().strip()
if req["resolvedSource"] != dict(
    reference=rev, binding="kind:iacstack-quickstart/" + spec["stackRef"]["name"]
):
    raise SystemExit(2)
expected = subprocess.check_output(["git", "-C", "/runner/source", "show", rev + ":expected.txt"])
source = spec.get("upstream")
result = (
    "ChangesDetected" if source and source["sha256"] != hashlib.sha256(expected).hexdigest() else "NoChanges"
)
Path(os.environ["CHECK_RESULT"]).write_text(
    json.dumps(
        dict(
            requestUID=req["requestUID"],
            eventID=req["eventID"],
            workflowUID=os.environ["IACSTACK_WORKFLOW_UID"],
            outcome=result,
        )
    )
)

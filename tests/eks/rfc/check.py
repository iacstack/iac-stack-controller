#!/usr/bin/env python3
"""Read a real public revision, never obtain a cloud or Kubernetes identity."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.request


def inspect(req, sha, fetch):
    spec = req["spec"]
    if not (re.fullmatch("[a-f0-9]{40}", sha) and req["version"] == "v1" and
            spec["alias"] == "compose-direct" and spec["operation"] == "Check" and
            spec["stackRef"]["name"] == "compose-consumer" and
            req["resolvedSource"]["reference"] == sha and
            req["resolvedSource"]["binding"].startswith("s3:")):
        raise ValueError("unsupported target")
    url = f"https://raw.githubusercontent.com/iacstack/iac-stack-controller/{sha}/tests/eks/rfc/expected.txt"
    with fetch(url, timeout=15) as reply:
        data = reply.read(128)
        if reply.status != 200 or reply.geturl() != url or data != b"contract-v1\n":
            raise ValueError("missing or unexpected contract")
    event = spec.get("upstream")
    if not event or event["name"] != "compose-producer" or event["version"] != "v1" or not re.fullmatch("[a-f0-9]{64}", event["sha256"]):
        raise ValueError("no verified projection")
    digest = hashlib.sha256(data.rstrip(b"\n")).hexdigest()
    return "NoChanges" if event["sha256"] == digest else "ChangesDetected"


if __name__ == "__main__":
    if Path("/var/run/secrets/kubernetes.io/serviceaccount/token").exists() or any(
            k in os.environ for k in ("AWS_ACCESS_KEY_ID", "AWS_CONTAINER_CREDENTIALS_FULL_URI", "AWS_WEB_IDENTITY_TOKEN_FILE")):
        raise SystemExit("unexpected identity")
    request = json.loads(base64.b64decode(os.environ["IACSTACK_CHECK"], validate=True))
    result = inspect(request, os.environ["SOURCE_SHA"], urllib.request.urlopen)
    receipt = dict(requestUID=request["requestUID"], eventID=request["eventID"],
                   workflowUID=os.environ["IACSTACK_WORKFLOW_UID"], outcome=result)
    Path(os.environ["CHECK_RESULT"]).write_text(json.dumps(receipt))

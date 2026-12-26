#!/usr/local/bin/python3
"""Kind-only observation of one specific tutorial resource. Never proxy arbitrary input."""
import base64
import json
import os
import ssl
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

TOKEN = Path("/var/run/secrets/kubernetes.io/serviceaccount")
TARGET = "https://kubernetes.default.svc/api/v1/namespaces/iacstack-quickstart/serviceaccounts/hello-stack"


class Observation(BaseHTTPRequestHandler):
    # Separate identity with only get on the target. Expose a boolean, never the object.
    def do_GET(self):
        if self.path != "/matches":
            self.send_error(404)
            return
        context = ssl.create_default_context(cafile=str(TOKEN / "ca.crt"))
        req = Request(TARGET, headers={"Authorization": "Bearer " + (TOKEN / "token").read_text().strip()})
        with urlopen(req, context=context, timeout=5) as result:
            target = json.load(result)
        matches = (target["metadata"]["annotations"]["message"] == "Reviewed in Kind"
                   and target["automountServiceAccountToken"] is False)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"yes" if matches else b"no")


def check():
    if (TOKEN / "token").exists():
        raise SystemExit("unexpected Kubernetes token")
    payload = json.loads(base64.b64decode(os.environ["IACSTACK_CHECK"], validate=True))
    spec = payload["spec"]
    source = payload["resolvedSource"]
    if (payload["version"] != "v1" or spec["operation"] != "Check"
            or spec["stackRef"]["name"] != "hello-stack" or spec["alias"] != "iacstack-kind-opa-pvc"
            or source["reference"] != "8066f4d95788f123340573ea6a6625a5b0f03921"
            or not source["binding"].startswith("pvc:argo-workflows/iacstack-kind-state/platform-system/hello-stack/"
                                                + spec["stackRef"]["uid"] + "/")):
        raise SystemExit("incorrect target")
    with urlopen("http://observation.iacstack-quickstart.svc:8080/matches", timeout=8) as response:
        outcome = {b"yes": "NoChanges", b"no": "ChangesDetected"}[response.read()]
    receipt = dict(requestUID=payload["requestUID"], eventID=payload["eventID"],
                   workflowUID=os.environ["IACSTACK_WORKFLOW_UID"], outcome=outcome)
    Path(os.environ["CHECK_RESULT"]).write_text(json.dumps(receipt))


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        HTTPServer(("0.0.0.0", 8080), Observation).serve_forever()
    else:
        check()

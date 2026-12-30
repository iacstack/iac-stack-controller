"""Keep the original consumer names and data, with Terraform-safe state keys."""
import base64
import gzip
import json

import events
import lab as l
from rfc_kind import command, get, run, status


def snapshot(names):
    states = {}
    for secret in get("secrets", namespace=l.TARGET)["items"]:
        key = secret["metadata"]["name"]
        n = key.removeprefix("tfstate-default-").removesuffix("-fixture")
        if n not in names:
            continue
        assert key == "tfstate-default-" + n + "-fixture"
        data = base64.b64decode(secret["data"]["tfstate"])
        doc = json.loads(gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data)
        resource, = [r for r in doc["resources"] if r["name"] == "example"]
        attrs = resource["instances"][0]["attributes"]
        assert attrs["metadata"][0]["name"] == n and attrs["data"]["message"] == l.data(n)
        states[n] = (secret["metadata"]["uid"], doc["lineage"], doc["serial"])
    assert len(states) == len(names)
    return states, {n: (l.snap(n), run(n)["sequence"], run(n)["workflowUID"], status(n).get("claim"))
                    for n in names}


def exercise(cfg):
    result = command("docker", "run", "--rm", "--network=none", "--entrypoint", "bash",
                     "parity-e2e-runner-terraform:" + l.LAB, "-ec", """
        cd /tmp
        printf 'terraform {\\n  backend "kubernetes" {}\\n}\\n' > main.tf
        printf '%s\\n' 'apiVersion: v1' 'kind: Config' 'current-context: lab' \
            'clusters: [{name: lab, cluster: {server: "https://127.0.0.1:1"}}]' \
            'contexts: [{name: lab, context: {cluster: lab, user: lab}}]' \
            'users: [{name: lab, user: {}}]' > /tmp/offline.yaml
        terraform version | head -1
        terraform init -no-color -input=false -backend-config=config_path=/tmp/offline.yaml -backend-config=secret_suffix=compose-consumer-0
    """, fail=False)
    diagnostic = " ".join((result.stderr + result.stdout).split())
    rejected = result.returncode and "secret_suffix must not end with" in diagnostic
    print("offline init", result.returncode, diagnostic[:240])
    events.trace(cfg, "compose-fanout", ["compose-consumer-" + str(i) for i in range(9)],
                 ["db", "db_list"], "before", "after", snapshot)
    assert rejected
    print("PASS negative control terraform init rejects numeric secret_suffix")

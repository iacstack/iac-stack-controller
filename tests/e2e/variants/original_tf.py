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
        terraform init -no-color -input=false -backend-config=secret_suffix=compose-consumer-0
    """, fail=False)
    assert result.returncode and "secret_suffix must not end with" in (result.stderr + result.stdout)
    print("PASS negative control terraform init rejects numeric secret_suffix")
    events.trace(cfg, "compose-fanout", ["compose-consumer-" + str(i) for i in range(9)],
                 ["db", "db_list"], "before", "after", snapshot)

"""Keep authorization and submission checks independent of late-bound web inputs."""
from copy import deepcopy
import json

import client as web
import composition as c
import lab as l
import live as v
import parents
from rfc_kind import NS, get, k, run


def simple(package, entry, row):
    if entry["name"] == "bundle":
        package["stacks"] = package["stacks"][:1]
        row.update(childIDs=["net"], dependencies={})


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, simple)
    ids, direct = web.requests()
    normalized = []
    for name, uid in ids.items():
        n = c.ready(name, uid, commit, 1, "served-by-kind")["net"]
        assert run(n)["sequence"] == 1
        normalized.append(get("iacstack", n)["spec"])
        c.as_user(c.WRITER, "patch", "iacstack", n, "--type=merge", "-p", '{"spec":{"suspend":true}}',
                  deny="Reserved child identity")
    assert normalized[0] == normalized[1]
    print("PASS separate parents equivalent single child", json.dumps(ids, sort_keys=True))
    wrong = deepcopy(direct)
    wrong["metadata"] = dict(name="outside", namespace="default")
    # Privileged lab operator has RBAC in default. Admission must still refuse this scope.
    denied = k("create", "-f", "-", data=json.dumps(wrong), fail=False)
    assert denied.returncode and "identity or scope denied" in denied.stderr
    assert not k("get", c.PARENT, "outside", "-n", "default", "--ignore-not-found", "-o", "name").stdout
    wrong["metadata"]["namespace"] = NS
    c.create(wrong, "other-team", deny="No grant")
    assert len(get(c.PARENT)["items"]) == 2
    print("PASS deny direct edits, alternate namespace and wrong team")
    web.revoke(cfg, ids, direct)

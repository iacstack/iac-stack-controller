"""Observe successive Check deliveries without accumulating closed attempts."""
from copy import deepcopy
import json
import os

import lab as l
from rfc_kind import EXEC, NS, cli, get, install, k, run, status, wait


def exercise(cfg, native, downstream):
    name = "compose-log"
    local = deepcopy(cfg)
    local["configRevision"] = "default-" + os.environ["CANDIDATE"][:12]
    install(local)
    l.new(name, value="synthetic-history-canary")
    initial = l.done(name)
    snapshot = downstream([name])
    records = set()
    for ordinal in range(1, 5):
        label = "inspect-" + str(ordinal)
        req = json.loads(cli("check", name, "--name", label, "-o", "json"))["receipt"]
        assert req["name"] == label
        check = wait(lambda: (s := get("iacstackcheckrequest", label).get("status", {})).get("phase")
                     in ("Succeeded", "Failed", "Blocked", "Rejected") and s, 100)
        assert check["phase"] == "Succeeded" and check["reason"] == "NoChanges"
        assert get(native, check["workflow"], EXEC)["metadata"]["uid"] == check["workflowUID"]
        event = "check-" + req["uid"]
        assert event not in records
        records.add(event)
        wait(lambda: status(name).get("check", {}).get("workflowUID") == check["workflowUID"], 30)
        st = status(name)
        assert "executionHistory" not in st and st["check"]["uid"] == req["uid"]
        assert "synthetic-history-canary" not in json.dumps(st["check"])
        assert downstream([name]) == snapshot and run(name)["workflowUID"] == initial["workflowUID"]
        print("current Check", ordinal, req["uid"], check["workflowUID"])
    k("-n", EXEC, "delete", native, check["workflow"], "--timeout=90s")
    assert not k("-n", EXEC, "get", native, check["workflow"], "--ignore-not-found", "-o", "name").stdout
    assert status(name)["check"] == st["check"] and downstream([name]) == snapshot
    print("PASS current Check readback-after-gc", initial["workflowUID"])

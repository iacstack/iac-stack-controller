"""Drain and page real native Check receipts across the history limits."""
from copy import deepcopy
import json
import os

import lab as l
from rfc_kind import EXEC, NS, cli, get, install, k, run, status, wait


def window(name):
    return status(name).get("executionHistory", {})


def pages(name):
    rows, extra = [], []
    while True:
        page = json.loads(cli("history", name, "--receipts", "-o", "json", "--limit", "7", *extra))
        rows.extend(page["items"])
        assert not page["partial"] and len(rows) <= 32
        if not page.get("nextCursor"):
            return rows
        extra = ["--continue", page["nextCursor"]]


def exercise(cfg, native, downstream):
    name = "compose-log"
    local = deepcopy(cfg)
    local["history"] = dict(enabled=True)
    local["configRevision"] = "default-" + os.environ["CANDIDATE"][:12]
    install(local)
    l.new(name, value="synthetic-history-canary")
    initial = l.done(name)
    snapshot = downstream([name])
    wait(lambda: window(name).get("nextOrdinal") == 2)
    first = window(name)["items"][0]
    records = [first["id"]]
    for ordinal in range(2, 35):
        if ordinal == 18:
            local["history"]["maxEntries"] = 32
            local["configRevision"] = "long-" + os.environ["CANDIDATE"][:12]
            install(local)
        label = "inspect-" + str(ordinal)
        req = json.loads(cli("check", name, "--name", label, "-o", "json"))["receipt"]
        assert req["name"] == label
        check = wait(lambda: (s := get("iacstackcheckrequest", label).get("status", {})).get("phase")
                     in ("Succeeded", "Failed", "Blocked", "Rejected") and s, 100)
        assert check["phase"] == "Succeeded" and check["reason"] == "NoChanges"
        assert get(native, check["workflow"], EXEC)["metadata"]["uid"] == check["workflowUID"]
        event = "check-" + req["uid"]
        assert event not in records
        records.append(event)
        wait(lambda: window(name).get("nextOrdinal") == ordinal + 1, 30)
        h = window(name)
        serialized = json.dumps(h, separators=(",", ":")).encode()
        assert len(serialized) <= 48 * 1024 and b"synthetic-history-canary" not in serialized
        ids = [it["id"] for it in h["items"]]
        assert ids == records[-len(ids):][::-1] and not h.get("partial")
        assert len(ids) <= (16 if ordinal <= 17 else 32)
        if ordinal in (17, 33, 34):
            assert h["evictedThrough"] == ordinal - len(ids)
            assert [r["id"] for r in pages(name)] == ids
            assert downstream([name]) == snapshot and run(name)["workflowUID"] == initial["workflowUID"]
            print("window", ordinal, len(ids), len(serialized), h["evictedThrough"], req["uid"])
    k("-n", EXEC, "delete", native, check["workflow"], "--timeout=90s")
    assert not k("-n", EXEC, "get", native, check["workflow"], "--ignore-not-found", "-o", "name").stdout
    assert [r["id"] for r in pages(name)] == ids and downstream([name]) == snapshot
    print("PASS native-check-history pagination eviction readback-after-gc", initial["workflowUID"])

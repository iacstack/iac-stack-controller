"""Grow real metadata after claim. Never patch status or fabricate a result."""
import json

import lab as l
import live as v
from rfc_kind import NS, get, k, patch, run, status, wait


def exercise(cfg):
    v.features(cfg)
    n = "compose-pressure"
    l.new(n, outputs=["db"])
    first = l.done(n)
    uid = v.uid(n)
    l.control(n, "claimed")
    path = l.D / "metadata-patch.json"

    def labels(count, value):
        path.write_text(json.dumps({"metadata": {"labels": {f"load{i}": value for i in range(count)}}}))
        k("-n", NS, "patch", "iacstack", n, "--type=merge", "--patch-file", str(path))

    def size():
        raw = k("-n", NS, "get", "iacstack", n, "--show-managed-fields", "-o", "json").stdout
        return len(json.dumps(json.loads(raw), separators=(",", ":")).encode())

    try:
        patch(n, inputs=dict(message="second"))
        active = wait(lambda: (u := status(n).get("claim", {}).get("workflowUID")) and u != first["workflowUID"] and u)
        # Adjust for managedFields on the current API server.
        start = size()
        labels(1000, "x" * 63)
        count = int((950 * 1024 - start) * 1000 / (size() - start))
        assert 7500 < count < 14000
        labels(count, "x" * 63)
        measured = size()
        assert 896 * 1024 < measured < 1010 * 1024, measured
        print("pressure after claim", uid, active, measured)
    finally:
        l.control(n, "run")
    second = l.done(n, 1)
    assert second["workflowUID"] == active and second["closure"] == "Confirmed"
    assert status(n)["outputs"] == {"db": "second"} and l.data(n) == "second"
    assert "executionHistory" not in status(n)
    patch(n, inputs=dict(message="third"))
    wait(lambda: any(e["reason"] == "ObjectBudgetExceeded" and e["involvedObject"]["uid"] == uid
                     for e in get("events")["items"]), 100)
    assert run(n)["workflowUID"] == active and run(n)["sequence"] == 2 and l.data(n) == "second"
    labels(count, None)
    final = l.done(n, 2)
    assert final["sequence"] == 3 and v.uid(n) == uid and l.data(n) == "third"
    assert status(n)["outputs"] == {"db": "third"}
    print("PASS closure under pressure refusal recovery", uid, active, final["workflowUID"], measured)

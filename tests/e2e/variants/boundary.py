"""Observe the real selected output map and separate v1 and v2 delivery."""
from hashlib import sha256
import json

import graph
import lab as l
import live as v
from rfc_kind import EXEC, get, patch, status, wait


PRODUCER = "compose-boundary"
KEYS = ["k" + str(i) for i in range(8)]


def publication(uid, x, last):
    obj = get("iacstack", PRODUCER)
    s = obj["status"]
    v1, v2 = s["outputPublication"], s["outputContractV2"]
    expected = dict.fromkeys(KEYS, "a" * 248)
    expected["k7"] = last * 247
    assert s["outputs"] == expected
    body = json.dumps(s["outputs"], sort_keys=True, separators=(",", ":")).encode()
    assert len(body) == 2048 and sha256(body).hexdigest() == v1["sha256"]
    assert v1["state"] == v2["freshness"] == "Fresh"
    assert obj["metadata"]["uid"] == v1["uid"] == v2["producerUID"] == uid
    assert v2["resolvedRevision"] == l.REF and {e["key"] for e in v2["entries"]} == set(KEYS)
    assert v1["generation"] == v2["generation"] == obj["metadata"]["generation"]
    for key in ("workflowUID", "sequence", "intentHash"):
        assert v1[key] == v2[key] == x[key]
    assert get(v.b.native(), x["workflow"], EXEC)["metadata"]["uid"] == x["workflowUID"]
    print("PASS full publication", len(body), uid, x["sequence"], x["workflowUID"], v1["sha256"],
          v2["comparison"], v2["eventDigest"])
    return v2


def exercise(cfg):
    v.features(cfg)
    n = PRODUCER
    l.new(n, value="full", outputs=KEYS)
    first = l.done(n)
    uid = v.uid(n)
    baseline = publication(uid, first, "b")
    assert baseline["comparison"] == "Baseline"
    prior = status(n)["outputs"]
    l.control(n, "claimed")
    try:
        patch(n, inputs=dict(message="gap"))
        active = wait(lambda: (u := status(n).get("claim", {}).get("workflowUID")) and u != first["workflowUID"] and u)
        held = status(n)
        assert held["outputPublication"]["state"] == held["outputContractV2"]["freshness"] == "Stale"
        print("PASS invalidated while claimed", uid, active)
    finally:
        l.control(n, "run")
    gap = l.done(n, first["sequence"])
    st = status(n)
    pub, ev = st["outputPublication"], st["outputContractV2"]
    assert gap["workflowUID"] == active and l.data(n) == "gap"
    assert pub["state"] == "Stale" and pub["workflowUID"] == first["workflowUID"]
    assert ev["freshness"] == "Unavailable" and ev["gap"] and not ev.get("dispatchPending")
    assert st["outputs"] == prior and not graph.requests()
    print("PASS 2049 unavailable without partial replacement", gap["sequence"], active, pub["state"], ev["freshness"])
    patch(n, inputs=dict(message="restored"))
    restored = l.done(n, gap["sequence"])
    fresh = publication(uid, restored, "c")
    assert fresh["coverageGap"] and fresh["eventDigest"] != baseline["eventDigest"]
    assert not fresh.get("gap")
    selected, independent = "compose-keycheck", "compose-vone"
    graph.subscribe(selected, n, ["k7"])
    graph.subscribe(independent, n, None)
    assert not graph.requests()
    before = v.downstream([selected, independent])
    patch(n, inputs=dict(message="changed"))
    changed = l.done(n, restored["sequence"])
    event = publication(uid, changed, "d")
    assert event["comparison"] == "Changed" and event["eventDigest"] != fresh["eventDigest"]
    assert {e["key"] for e in event["entries"] if e["change"] != "Unchanged"} == {"k7"}
    for consumer, version in ((selected, "v2"), (independent, "v1")):
        observed, outcome = graph.observed(consumer, n, changed["workflowUID"])
        assert observed == version and outcome["reason"] == "ChangesDetected" and outcome["closure"] == "Confirmed"
        q, = [r for r in graph.requests() if r["spec"]["stackRef"]["name"] == consumer]
        ref = q["spec"]["upstream"]
        digest = event["eventDigest"] if version == "v2" else sha256(b"changed").hexdigest()
        assert ref["sha256"] == digest and ref["sequence"] == changed["sequence"]
        print("PASS subscribed check", version, ref["uid"], ref["workflowUID"], ref["sequence"],
              digest, q["metadata"]["uid"], outcome["workflowUID"])
    assert len(graph.requests()) == 2 and not get("iacstackapproval")["items"]
    assert v.downstream([selected, independent]) == before
    print("PASS read-only checks retained downstream UIDs, effects, claims and state")

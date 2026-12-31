"""Independent output, edge, provenance and native Check observations."""
import json
import lab as l
import live as v
from rfc_kind import EXEC, NS, get, k, patch, status, wait


def requests():
    return get("iacstackcheckrequests")["items"]


def observed(n, source, workflow):
    def finished():
        for q in requests():
            up = q["spec"].get("upstream", {})
            if (q["spec"]["stackRef"]["name"] == n and up.get("name") == source
                    and up["workflowUID"] == workflow and q.get("status", {}).get("phase") in
                    ("Succeeded", "Failed", "Blocked", "Rejected")):
                return q

    q = wait(finished)
    s = q["status"]
    for name in (source, n):
        state = status(name)
        assert "executionHistory" not in state
        for field in ("outputContractV2", "dependencyImpactV2"):
            assert len(json.dumps(state.get(field, {}), separators=(",", ":")).encode()) <= 16384
    up = q["spec"]["upstream"]
    assert up["uid"] == v.uid(source) and q["spec"]["stackRef"]["uid"] == v.uid(n)
    if s.get("workflowUID"):
        assert get(v.b.native(), s["workflow"], EXEC)["metadata"]["uid"] == s["workflowUID"]
    print("edge", source, up["uid"], up["version"], up["sha256"], n, q["metadata"]["uid"],
          s.get("workflowUID"), s["phase"], s["reason"])
    return up["version"], s


def subscribe(n, source, keys, **extra):
    edge = dict(name=source, checkOnOutputChange=True)
    if keys:
        edge["checkOutputKeys"] = keys
    l.new(n, dependsOn=[edge], **extra)
    l.done(n)


def chain():
    a, b, c, d = "compose-first", "compose-middle", "compose-last", "compose-unreadable"
    l.new(a, outputs=["db"])
    l.done(a)
    subscribe(b, a, ["db"], outputs=["db"])
    subscribe(c, b, ["db"])
    subscribe(d, a, ["db"])
    baseline = v.downstream([b, c, d])
    patch(a, inputs=dict(message="changed"))
    x = l.done(a, 1)
    version, good = observed(b, a, x["workflowUID"])
    assert version == "v2" and good["reason"] == "ChangesDetected"
    version, failed = observed(d, a, x["workflowUID"])
    assert version == "v2" and failed["phase"] in ("Blocked", "Failed")
    assert failed.get("workflowUID") and len(requests()) == 2
    assert v.downstream([b, c, d]) == baseline
    assert not get("iacstackapproval")["items"]
    assert not any(q["spec"]["stackRef"]["uid"] == v.uid(c) for q in requests())
    print("PASS failed reader and changed check left downstream intact")
    before = v.downstream([c])
    patch(b, inputs=dict(message="republished"))
    second = l.done(b, 1)
    version, leaf = observed(c, b, second["workflowUID"])
    assert version == "v2" and leaf["reason"] == "ChangesDetected"
    assert len(requests()) == 3 and v.downstream([c]) == before
    print("PASS republish only", second["workflowUID"], status(b)["outputContractV2"]["eventDigest"])


def contracts():
    producer = "compose-typed"
    old, filtered = "compose-vone", "compose-vtwo"
    l.new(producer, value="a|[1,2]", outputs=["db", "structured"])
    initial = l.done(producer)
    uid = v.uid(producer)
    assert status(producer)["outputs"]["structured"] == [1, 2]
    subscribe(filtered, producer, ["structured"])
    subscribe(old, producer, None)
    before = v.downstream([filtered, old])
    previous = initial
    for index, value, change in [(2, "b|[2,1]", "Changed"), (3, 'c|{"flag":false}', "TypeChanged")]:
        patch(producer, inputs=dict(message=value))
        previous = l.done(producer, index - 1)
        contract = status(producer)["outputContractV2"]
        assert contract["workflowUID"] == previous["workflowUID"]
        assert {e["key"]: e["change"] for e in contract["entries"]}["structured"] == change
        for name, expected in ((filtered, "v2"), (old, "v1")):
            version, outcome = observed(name, producer, previous["workflowUID"])
            assert version == expected and outcome["reason"] == "ChangesDetected"
        assert len([q for q in requests() if q["spec"]["upstream"]["workflowUID"] == previous["workflowUID"]]) == 2
        assert v.downstream([filtered, old]) == before
        print("PASS comparison", change, contract["eventDigest"], contract["producerUID"])
    l.control(producer, "claimed")
    try:
        patch(producer, inputs=dict(message="d|null"))
        wait(lambda: (u := status(producer).get("claim", {}).get("workflowUID")) and u != previous["workflowUID"])
        held = status(producer)
        assert held.get("outputContractV2", {}).get("freshness") != "Fresh"
        assert held.get("outputPublication", {}).get("state") != "Fresh"
        print("PASS stale during claim", held.get("outputContractV2", {}).get("freshness"))
    finally:
        l.control(producer, "run")
    x = l.done(producer, 3, None)
    st = status(producer)
    print("null", x["reason"], x["closure"], st.get("outputPublication", {}).get("state"),
          st.get("outputContractV2", {}).get("freshness"))
    assert st.get("outputPublication", {}).get("state") != "Fresh"
    assert st.get("outputContractV2", {}).get("freshness") != "Fresh"
    patch(producer, outputs=["db"], inputs=dict(message="e|false"))
    y = l.done(producer, 4)
    st = status(producer)
    assert set(st["outputs"]) == {"db"} and st["outputContractV2"]["comparison"] == "Baseline"
    print("PASS withdrawn key", y["workflowUID"], st["outputContractV2"]["eventDigest"])
    k("-n", NS, "delete", "iacstack", producer, "--timeout=90s")
    l.new(producer, value="f|false", outputs=["db", "structured"])
    fresh = l.done(producer)
    st = status(producer)
    assert uid != v.uid(producer) == st["outputContractV2"]["producerUID"]
    assert st["outputContractV2"]["comparison"] == "Baseline"
    assert not any(q["spec"].get("upstream", {}).get("uid") == v.uid(producer) for q in requests())
    assert v.downstream([filtered, old]) == before
    print("PASS recreated producer", uid, v.uid(producer), fresh["workflowUID"])


def exercise(cfg):
    v.features(cfg)
    assert all([v.test_case(chain), v.test_case(contracts)])

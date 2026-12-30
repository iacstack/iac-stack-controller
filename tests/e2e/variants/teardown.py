"""Observe the full five minute resync after removal of a non-owned dependent."""
import time

import composition as c
import lab as l
import live as v
import parents
from rfc_kind import EXEC, NS, get, k, run, status


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, parents.package_options)
    name, peer = "resync-teardown", "compose-outside"
    c.create(c.generate(name, "pair"))
    parent = get(c.PARENT, name)["metadata"]["uid"]
    pair = c.ready(name, parent, commit, 2)
    app, net = pair["app"], pair["net"]
    original = c.members(parent)
    before = v.downstream([app, net])
    l.new(peer, dependsOn=[dict(name=net)], suspend=True)
    c.change(name, dict(teardown=dict(mode="Destroy", parentUID=parent,
                                      renderDigest=c.state(name)["renderDigest"])), "operator")
    blocked = parents.actor(name, "Blocked", "Operator", "net")
    assert blocked["reason"] == "TeardownBlocked"
    time.sleep(6)
    assert not run(peer) and v.downstream([app, net]) == before
    print("PASS external dependent prevented teardown", parent, v.uid(peer))
    l.control(net, "fail")
    try:
        k("-n", NS, "delete", "iacstack", peer, "--timeout=90s")
        start = time.monotonic()
        # Unowned objects can disappear without triggering a parent watch.
        gone = l.done(app, 1, timeout=450)
        broken = l.done(net, 1, None)
        print("terminal elapsed seconds", round(time.monotonic()-start, 2))
        assert gone["intent"]["operation"] == broken["intent"]["operation"] == "destroy"
        assert gone["sequence"] == broken["sequence"] == 2
        native = get(v.b.native(), broken["workflow"], EXEC)
        print("terminal native", native["metadata"]["uid"], native["status"]["phase"], broken["reason"],
              bool(status(net).get("claim")), broken.get("retryEligible"))
        st = parents.actor(name, "Blocked", "Operator", "net")
        assert st["reason"] == "TeardownBlocked"
        v.replace_leader()
        assert c.members(parent) == original and not l.cm(app) and l.data(net) == "initial"
        assert v.b.state_items([net])[net] == before[0][net] and l.snap(net) == before[1][net][0]
        assert [(run(n)["sequence"], run(n)["workflowUID"]) for n in (app, net)] == [
            (2, x["workflowUID"]) for x in (gone, broken)]
        # In this Argo fixture validation fails before the plan can publish
        # its required outputs. Check the failed native and the unaffected target.
        assert native["metadata"]["uid"] == broken["workflowUID"]
        assert native["status"]["phase"] in ("Error", "Failed")
        assert any(node.get("templateName") == "plan" and node.get("phase") in ("Error", "Failed")
                   for node in native["status"]["nodes"].values())
        assert v.ARGO and broken["reason"] == "InvalidExecutionContract" and broken["closure"] == "Confirmed"
        assert not broken.get("retryEligible") and not status(net).get("claim")
        print("PASS failed Argo plan", broken["workflowUID"], native["status"]["phase"], broken["reason"])
        print("PASS partial teardown stops", parent, gone["workflowUID"], broken["workflowUID"])
    finally:
        l.control(net, "run")

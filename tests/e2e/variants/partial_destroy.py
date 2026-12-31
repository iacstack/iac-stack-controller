"""Observe an unowned blocker disappearing without changing reconciliation timers."""
import time

import composition as c
import lab as l
import live as v
import parents
from rfc_kind import EXEC, NS, get, k, run, wait


def snapshot(name, children, since):
    obj = get(c.PARENT, name)
    st = obj["status"]
    header = (obj["metadata"]["uid"], obj["metadata"]["resourceVersion"], st["phase"], st["reason"])
    rows = {}
    for child in children:
        stack = get("iacstack", child)
        x = stack["status"]["execution"]
        destroy = stack["spec"]["lifecycle"].get("destroy", False)
        rows[child] = (stack["metadata"]["uid"], destroy, x["sequence"], x.get("workflowUID"),
                       x["intent"]["operation"], x.get("reason"), x.get("closure"), x.get("finishedAt"))
    print("teardown sample", round(time.monotonic() - since, 2), *header, rows)
    return rows


def counters():
    leader = v.leader()
    raw = k("get", "--raw", f"/api/v1/namespaces/{NS}/pods/{leader}:8080/proxy/metrics").stdout
    values = [line for line in raw.splitlines() if line.startswith("controller_runtime_reconcile_total{")
              and 'controller="iacstack-composition"' in line]
    print("composition reconciles", leader, values)


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, parents.package_options)
    name, peer = "blocked-teardown", "compose-external"
    c.create(c.generate(name, "pair"))
    uid = get(c.PARENT, name)["metadata"]["uid"]
    pair = c.ready(name, uid, commit, 2)
    app, net = pair["app"], pair["net"]
    members = c.members(uid)
    before = v.downstream([app, net])
    initial = {n: run(n)["workflowUID"] for n in (app, net)}
    l.new(peer, dependsOn=[dict(name=net)], suspend=True)
    token = dict(mode="Destroy", parentUID=uid, renderDigest=c.state(name)["renderDigest"])
    c.change(name, dict(teardown=token), "operator")
    assert parents.actor(name, "Blocked", "Operator", "net")["reason"] == "TeardownBlocked"
    time.sleep(6)
    assert not run(peer) and v.downstream([app, net]) == before
    print("PASS external dependent prevented teardown", uid, v.uid(peer))
    l.control(net, "fail")
    try:
        counters()
        k("-n", NS, "delete", "iacstack", peer, "--timeout=90s")
        assert not k("-n", NS, "get", "iacstack", peer, "--ignore-not-found", "-o", "name").stdout
        start = time.monotonic()
        print("peer absent", uid, "observer budget 450s")
        next_sample = 0

        def app_terminal():
            nonlocal next_sample
            elapsed = time.monotonic() - start
            if elapsed >= next_sample:
                snapshot(name, (app, net), start)
                counters()
                next_sample = elapsed + 30
            x = run(app)
            if x["sequence"] > 1 and x.get("closure") in ("Confirmed", "Unknown"):
                return x
            # If the network advanced between GETs, resample the app to avoid a torn read.
            if get("iacstack", net)["spec"]["lifecycle"].get("destroy"):
                assert run(app).get("reason") == "Verified" and not l.cm(app)

        # Only this wait spans the five-minute resync for removal of the unowned peer.
        gone = wait(app_terminal, 450)
        print("app terminal", round(time.monotonic()-start, 2), gone["workflowUID"], gone.get("finishedAt"))
        assert gone["reason"] == "Verified" and gone["closure"] == "Confirmed" and gone["finishedAt"]
        assert not l.cm(app)
        broken = l.done(net, 1, None)
        assert broken["reason"] != "Verified"
        assert parents.actor(name, "Blocked", "Operator", "net")["reason"] == "TeardownBlocked"
        counters()

        def locked():
            parent = get(c.PARENT, name)
            assert parent["metadata"]["uid"] == uid and parent["spec"]["teardown"] == token
            assert parent["status"]["reason"] == "TeardownBlocked" and c.members(uid) == members
            rows = snapshot(name, (app, net), start)
            natives = get(v.b.native(), namespace=EXEC)["items"]
            for n, x in ((app, gone), (net, broken)):
                assert x["sequence"] == 2 and x["intent"]["operation"] == "destroy"
                assert rows[n][:5] == (members[n], True, 2, x["workflowUID"], "destroy")
                children = [f for f in natives if (f["metadata"].get("labels", {}).get("iacstack.io/stack-name")
                            if v.ARGO else f["metadata"]["annotations"]["iacstack.io/stack"]) == n]
                assert len(children) == 2 and {f["metadata"]["uid"] for f in children} == {initial[n], x["workflowUID"]}
                native, = [f for f in children if f["metadata"]["uid"] == x["workflowUID"]]
                st = native["status"]
                phase = st["phase"] if v.ARGO else next(item["status"] for item in st["conditions"]
                                                       if item["type"] == "Succeeded")
                print("destroy native", n, x["workflowUID"], phase, x["reason"], x["closure"])
                assert phase in (("Succeeded", "True") if n == app else ("Error", "Failed", "False"))
            assert not l.cm(app) and l.data(net) == "initial"
            assert v.b.state_items([net])[net] == before[0][net] and l.snap(net) == before[1][net][0]
            return rows

        frozen = locked()
        v.replace_leader()
        time.sleep(5)
        assert locked() == frozen
        print("PASS partial teardown stops", uid, gone["workflowUID"], broken["workflowUID"])
    finally:
        l.control(net, "run")

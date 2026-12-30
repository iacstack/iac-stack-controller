"""Deny mixed teardown and incompatible upgrade and cancel after a child claim."""
import json
import composition as c
import lab as l
import live as v
import parents
from rfc_kind import EXEC, get, k, run, status, wait


def incompatible(package, entry, row):
    if entry["name"] != "bundle":
        return
    package["stacks"] = package["stacks"][:2]
    package["stacks"][0]["spec"]["lifecycle"] = dict(deletionPolicy="Retain")
    row.update(childIDs=["net", "app"], dependencies=dict(app=["net"]))
    for obj in (package, entry, row):
        obj.update(name="single", version="2.0.0")
    entry["path"] = "catalog/single/2.0.0/template.yaml"
    file = l.D / "catalog-source" / entry["path"]
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps(package, sort_keys=True))


def upgrade(commit, ref):
    name = "upgrade-offer"
    c.create(c.generate(name, "single"))
    uid = get(c.PARENT, name)["metadata"]["uid"]
    n = c.ready(name, uid, commit, 1)["app"]
    original = v.downstream([n])
    c.change(name, dict(templateRef=ref), deny="No grant")
    c.change(name, dict(templateRef=ref), "operator")
    st = parents.actor(name, "Blocked", "Operator")
    assert st["reason"] == "MigrationRequired"
    assert list(c.members(uid)) == [n] and v.downstream([n]) == original
    print("PASS incompatible upgrade", uid, v.uid(n), st["template"]["commit"])


def mixed(commit, ref):
    name = "mixed-policy"
    doc = c.generate(name, "single")
    doc["spec"]["templateRef"] = ref
    c.create(doc)
    uid = get(c.PARENT, name)["metadata"]["uid"]
    children = c.ready(name, uid, commit, 2)
    before = v.downstream(list(children.values()))
    c.change(name, dict(teardown=dict(mode="Destroy", parentUID=uid,
                                     renderDigest=c.state(name)["renderDigest"])), "operator")
    result = parents.actor(name, "Blocked", "Operator", "net")
    assert result["reason"] == "TeardownBlocked" and v.downstream(list(children.values())) == before
    print("PASS mixed lifecycle blocked", uid, sorted(c.members(uid).values()))


def cancel(commit):
    name = "claimed-edit"
    c.create(c.generate(name, "single"))
    uid = get(c.PARENT, name)["metadata"]["uid"]
    n = c.ready(name, uid, commit, 1)["app"]
    first = run(n)
    original = l.snap(n)
    l.control(n, "claimed")
    try:
        c.change(name, dict(parameters=dict(message="second")))
        active = wait(lambda: (u := status(n).get("claim", {}).get("workflowUID"))
                      and u != first["workflowUID"] and u)
        current = run(n)
        assert current["sequence"] == 2 and current["workflowUID"] == active
        c.change(name, dict(suspend=True))
        wait(lambda: get("iacstack", n)["spec"].get("suspend"))
        assert l.ready_claim(n) == active and l.snap(n) == original
        spec = dict(shutdown="Terminate") if v.ARGO else dict(status="Cancelled")
        k("-n", EXEC, "patch", v.b.native(), current["workflow"], "--type=merge", "-p", json.dumps(dict(spec=spec)))
        ended = l.done(n, 1, None)
        assert ended["closure"] == "Unknown" and ended["workflowUID"] == active and not ended.get("finishedAt")
        assert not ended.get("retryEligible")
    finally:
        l.control(n, "run")
    st = parents.actor(name, "Blocked", "Operator")
    assert st["reason"] == "OutcomeUncertain"
    v.replace_leader()
    assert run(n)["sequence"] == 2 and l.snap(n) == original
    assert c.members(uid) == {n: v.uid(n)}
    print("PASS interrupted claimed child", uid, v.uid(n), active, st["reason"])


def exercise(cfg):
    v.features(cfg)
    def customize(package, entry, row):
        cfg["composition"]["grants"]["team"]["upgrade"] = dict(users=["operator"])
        incompatible(package, entry, row)

    commit = parents.configure(cfg, customize)
    e = cfg["composition"]["sources"][0]["entries"][-1]
    ref = {key: e[key] for key in ("name", "version", "digest")}
    checks = [v.test_case(upgrade, commit, ref), v.test_case(mixed, commit, ref), v.test_case(cancel, commit)]
    if l.ENGINE == "terraform":
        checks.append(v.test_case(parents.teardown, commit))
    assert all(checks)

"""Check authorization, frozen revisions and real child decisions on one catalog."""
from hashlib import sha256
import json
import os

import composition as c
import lab as l
import live as v
from rfc_kind import NS, apply, cli, command, get, install, k, pending, run, wait


def git(*args):
    return command("git", "-C", str(l.D / "catalog-source"), *args).stdout.strip()


def configure(cfg, customize):
    c.catalog(cfg)
    index = json.loads(get("cm", c.AUDIENCE)["data"]["catalog.json"])
    source = cfg["composition"]["sources"][0]
    root = l.D / "catalog-source"
    for entry, row in zip(source["entries"], index["entries"]):
        file = root / entry["path"]
        package = json.loads(file.read_text())
        customize(package, entry, row)
        file.write_text(json.dumps(package, sort_keys=True))
        entry["digest"] = row["digest"] = "sha256:" + sha256(file.read_bytes()).hexdigest()
    git("add", "catalog")
    git("-c", "user.name=lab", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "scenarios")
    commit = source["commit"] = git("rev-parse", "HEAD")
    git("tag", "local-catalog", commit)
    cfg["configRevision"] = index["configRevision"] = "cases-" + os.environ["CANDIDATE"][:12]
    apply(l.obj("ConfigMap", c.AUDIENCE, NS, "v1", data={"catalog.json": json.dumps(index)}))
    command("docker", "cp", str(root / "catalog"), c.NODE + ":" + c.ROOT)
    install(cfg)
    wait(lambda: json.loads(get("cm", "iacstack-capabilities")["data"]["capabilities.json"])
         .get("configRevision") == cfg["configRevision"])
    print("catalog pin", commit)
    return commit


def package_options(package, entry, row):
    if entry["name"] == "single":
        spec = package["stacks"][0]["spec"]
        spec.update(reconciliation=dict(mode="OnDemand"), lifecycle=dict(deletionPolicy="Retain"))
    elif entry["name"] == "bundle":
        alias = "review-" + l.ENGINE
        entry["workflows"].append(alias)
        spec = package["stacks"][-1]["spec"]
        spec.update(workflowRef=dict(name=alias), reconciliation=dict(driftCheckInterval="45s"))


def actor(name, phase, who, child=None):
    c.phase(name, phase, 360)
    doc = json.loads(c.as_user(c.WRITER, "get", c.PARENT, name, "-o", "json"))
    st = doc["status"]
    action = st["nextAction"]
    assert st["observedGeneration"] == doc["metadata"]["generation"]
    assert st["phase"] == phase and action["actor"] == who and action["code"] == st["reason"]
    if child:
        assert action["childID"] == child
    print("PASS next actor", name, phase, action["code"], who, action.get("childID"), st["observedGeneration"])
    return st


def on_demand(commit):
    name = "request-only"
    c.create(c.generate(name, "single"))
    st = actor(name, "WaitingForRequest", "Operator", "app")
    child = st["children"][0]
    n = child["name"]
    assert st["template"]["commit"] == commit and not run(n) and not l.data(n)
    git("tag", "-f", "local-catalog", "HEAD^")
    v.replace_leader()
    assert git("rev-parse", "local-catalog") != commit
    assert c.state(name)["template"]["commit"] == commit and not run(n)
    cli("run", n, "--name", "once", "-o", "json")
    x = l.done(n, expect="RunSucceeded")
    assert x["trigger"] == "RunRequest" and get("iacstackrunrequest", "once")["status"]["phase"] == "Succeeded"
    assert x["sequence"] == 1 and l.data(n) == "initial"
    assert get("iacstack", n)["metadata"]["uid"] == child["uid"]
    print("PASS OnDemand", n, child["uid"], x["workflowUID"], st["template"]["digest"])


def six(commit):
    name = "six-gates"
    c.create(c.generate(name, "bundle"))
    uid = get(c.PARENT, name)["metadata"]["uid"]
    st = actor(name, "WaitingForApproval", "Reviewer", "jobs")
    assert st["template"]["commit"] == commit
    members = c.members(uid)
    assert len(members) == 6 and st["counts"].get("Ready", 0) < 6
    n = next(x["name"] for x in st["children"] if x["id"] == "jobs")
    gate = pending(n)
    assert not l.data(n)
    cli("approve", n, "--plan-id", gate["approval"]["planID"])
    x = l.done(n)
    assert x["workflowUID"] == gate["workflowUID"]
    actor(name, "Ready", "Controller")
    assert all(l.data(k) == "initial" for k in members)
    l.drift(n)
    g = pending(n, x["workflowUID"])
    assert g["trigger"] == "DriftCheck" and g["workflowUID"] != x["workflowUID"]
    actor(name, "WaitingForApproval", "Reviewer", "jobs")
    cli("reject", n, "--plan-id", g["approval"]["planID"])
    denied = l.done(n, x["sequence"], None)
    assert denied["workflowUID"] == g["workflowUID"] and denied["result"] == "ReconcileBlocked"
    assert denied["acceptedApproval"]["decision"] == "Reject"
    assert c.members(uid) == members and l.data(n) == "external"
    wait(lambda: c.state(name)["phase"] in ("Blocked", "Failed", "DriftDetected"))
    print("PASS bundle drift rejection", uid, sorted(members.values()), x["workflowUID"], g["workflowUID"])
    c.change(name, dict(parameters=dict(message="corrected")))
    gate = pending(n, g["workflowUID"])
    assert gate["approval"]["planID"] != g["approval"]["planID"]
    cli("approve", n, "--plan-id", g["approval"]["planID"], reject=True)
    assert l.data(n) == "external" and c.state(name)["phase"] != "Ready"
    cli("approve", n, "--plan-id", gate["approval"]["planID"])
    actor(name, "Ready", "Controller")
    assert all(l.data(k) == "corrected" for k in members) and c.members(uid) == members
    print("PASS six edited", uid, gate["workflowUID"])


def teardown(commit):
    name = "blocked-teardown"
    c.create(c.generate(name, "pair"))
    uid = get(c.PARENT, name)["metadata"]["uid"]
    children = c.ready(name, uid, commit, 2)
    app, net = children["app"], children["net"]
    peer = "compose-external"
    l.new(peer, dependsOn=[dict(name=net)], suspend=True)
    token = dict(teardown=dict(mode="Destroy", parentUID=uid, renderDigest=c.state(name)["renderDigest"]))
    c.change(name, token, "operator")
    actor(name, "Blocked", "Operator", "net")
    assert all(run(child)["sequence"] == 1 and l.data(child) == "initial" for child in children.values())
    print("PASS external dependent prevented teardown", uid, v.uid(peer))
    l.control(net, "fail")
    try:
        k("-n", NS, "delete", "iacstack", peer, "--timeout=90s")
        l.done(app, 1)
        broken = l.done(net, 1, None)
        assert broken["intent"]["operation"] == "destroy" and broken["reason"] != "Verified"
        actor(name, "Blocked", "Operator", "net")
        before = [(run(n)["sequence"], run(n)["workflowUID"]) for n in (app, net)]
        v.replace_leader()
        assert not l.cm(app) and l.data(net) == "initial"
        assert before == [(run(n)["sequence"], run(n)["workflowUID"]) for n in (app, net)]
        print("PASS partial teardown stops", uid, before, broken["reason"])
    finally:
        l.control(net, "run")


def exercise(cfg):
    v.features(cfg)
    commit = configure(cfg, package_options)
    if os.environ["GROUP"] == "teardown":
        teardown(commit)
        return
    results = [v.test_case(on_demand, commit)]
    with v.b.review_access():
        results.append(v.test_case(six, commit))
    assert all(results)

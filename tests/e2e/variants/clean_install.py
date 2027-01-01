"""One clean chart installation per engine, binary and feature selection."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os

import yaml

import client
import composition as c
import lab as l
import live as v
import parents
import readers
from rfc_kind import EXEC, NS, ROOT, apply, cli, command, get, install, k, pending, run, wait


PROFILE = os.environ["PROFILE"]
PARENT = "review-service"
INTERNAL = "lab-internal"


def prepare_catalog(cfg, negatives):
    # clean_setup.py defers chart installation until the final mount and pins exist.
    c.catalog(cfg)
    index = json.loads(get("cm", c.AUDIENCE)["data"]["catalog.json"])
    source = cfg["composition"]["sources"][0]
    root = l.D / "catalog-source"
    for entry, row in zip(source["entries"], index["entries"], strict=True):
        if entry["name"] == "single":
            file = root / entry["path"]
            package = json.loads(file.read_text())
            readers.governed(package, entry, row)
            file.write_text(json.dumps(package, sort_keys=True))
            entry["digest"] = row["digest"] = "sha256:" + sha256(file.read_bytes()).hexdigest()
        elif negatives and entry["name"] == "pair":
            entry.update(visibility=[INTERNAL], consumeGrant="internal")
            cfg["composition"]["grants"]["internal"] = dict(create=dict(users=["internal-operator"]))
    parents.git("add", "catalog")
    parents.git("-c", "user.name=lab", "-c", "user.email=test@example.invalid", "commit", "-qm", "review")
    source["commit"] = parents.git("rev-parse", "HEAD")
    if negatives:
        private = dict(index, entries=[r for r in index["entries"] if r["name"] == "pair"])
        index["entries"] = [r for r in index["entries"] if r["name"] != "pair"]
        apply(l.obj("ConfigMap", INTERNAL, NS, "v1", data={"catalog.json": json.dumps(private)}))
    apply(l.obj("ConfigMap", c.AUDIENCE, NS, "v1", data={"catalog.json": json.dumps(index)}))
    command("docker", "cp", str(root / "catalog"), c.NODE + ":" + c.ROOT)


def capabilities(cfg, composition, v2):
    if not composition and not v2:
        assert not k("-n", NS, "get", "cm", "iacstack-capabilities", "--ignore-not-found", "-o", "name").stdout
        print("PASS direct profile without discovery ConfigMap")
        return

    def published():
        cm = get("cm", "iacstack-capabilities")
        caps = json.loads(cm.get("data", {}).get("capabilities.json", "{}"))
        if (caps.get("configRevision") == cfg["configRevision"] and
                caps.get("composition") == ("v1beta1" if composition else "disabled") and
                caps.get("catalog") == ("v1" if composition else "disabled") and
                caps.get("outputContracts") == ("v2" if v2 else "disabled")):
            return caps
    caps = wait(published, 110)
    assert caps["schema"] == "iacstack.io/capabilities/v1" and caps["controllerVersion"] == "v0.9.2"
    assert caps["history"] == "disabled"
    ttl = datetime.fromisoformat(caps["readyUntil"].replace("Z", "+00:00")) - datetime.now(timezone.utc)
    assert 0 < ttl.total_seconds() <= 181
    print("PASS discovery", PROFILE, {k: caps[k] for k in ("schema", "controllerVersion", "configRevision",
          "composition", "catalog", "outputContracts", "history", "readyUntil")})


def identities():
    return tuple(sorted(m["metadata"]["uid"] for m in get(kind, namespace=ns)["items"])
                 for kind, ns in ((c.PARENT, NS), ("iacstack", NS), ("iacstackapprovals", NS),
                                  (v.b.native(), EXEC), ("cm", l.TARGET)))


def denied_offering(doc):
    client.permission(c.WRITER, "catalog-reader", [dict(apiGroups=[""], resources=["configmaps"],
                      verbs=["get"], resourceNames=[c.AUDIENCE, "iacstack-capabilities"])])
    public = json.loads(c.as_user(c.WRITER, "get", "cm", c.AUDIENCE, "-o", "json"))
    assert "pair" not in [r["name"] for r in json.loads(public["data"]["catalog.json"])["entries"]]
    c.as_user(c.WRITER, "get", "cm", INTERNAL, deny="Forbidden")
    internal, = json.loads(get("cm", INTERNAL)["data"]["catalog.json"])["entries"]
    forged = deepcopy(doc)
    forged["metadata"]["name"] = "not-offered"
    forged["spec"]["templateRef"] = {key: internal[key] for key in ("name", "version", "digest")}
    before = identities()
    c.create(forged, deny="No grant")
    assert identities() == before and not before[0] and not before[1]
    print("PASS internal discovery forbidden and consumption denied, zero new UIDs")


def denied_decision(n, gate):
    apply(l.obj("ServiceAccount", "receipts", NS, "v1"))
    l.grant(NS, "receipt-only", "receipts", [
        dict(apiGroups=["iacstack.io"], resources=["iacstacks"], resourceNames=[n], verbs=["get"])], source=NS)
    before = identities()
    with readers.limited():
        assert get("iacstack", n)["status"]["execution"]["workflowUID"] == gate["workflowUID"]
        perm = k("auth", "can-i", "create", "iacstackapprovals", "-n", NS, fail=False)
        assert perm.returncode and perm.stdout.strip() == "no"
        denied = k("iacstack", "reject", n, "-n", NS, "--plan-id", gate["approval"]["planID"], fail=False)
        assert denied.returncode and "could not create the approval decision" in denied.stderr
    assert identities() == before and not before[2] and not l.data(n)
    assert run(n)["workflowUID"] == gate["workflowUID"] and run(n)["approvalState"] == "Pending"
    print("PASS decision without approval permission denied, zero new UIDs", gate["workflowUID"])


def revoked_creation(cfg, doc, n):
    frozen = identities(), l.snap(n)
    cfg["composition"]["grants"]["team"]["create"]["users"] = ["replacement"]
    install(cfg)
    again = deepcopy(doc)
    again["metadata"]["name"] = "after-revocation"
    c.create(again, deny="No grant")
    assert (identities(), l.snap(n)) == frozen
    assert run(n)["sequence"] == 1
    print("PASS create after revocation denied, zero new UIDs or effect", v.uid(n))


def exercise(cfg):
    assert PROFILE in {"direct", "composition", "v2", "both"}
    composition = PROFILE in ("composition", "both")
    v2 = PROFILE in ("v2", "both")
    negatives = PROFILE == "composition" and v.ARGO == (l.ENGINE == "terraform")
    if v2:
        v.features(cfg)
    if composition:
        prepare_catalog(cfg, negatives)
    assert not get("iacstack")["items"]
    assert not k("-n", NS, "get", "deployment", "candidate", "--ignore-not-found", "-o", "name").stdout
    assert not json.loads(command("helm", "list", "-n", NS, "--all", "-f", "^candidate$", "-o", "json").stdout)
    install(cfg)
    release, = json.loads(command("helm", "list", "-n", NS, "-f", "^candidate$", "-o", "json").stdout)
    assert int(release["revision"]) == 1 and release["status"] == "deployed"
    print("PASS clean install", PROFILE, release["revision"], get("deployment", "candidate")["metadata"]["uid"])
    capabilities(cfg, composition, v2)
    if composition:
        doc = c.generate(PARENT, "single")
        if negatives:
            denied_offering(doc)
        c.create(doc)
        parent = get(c.PARENT, PARENT)["metadata"]["uid"]
        child, = parents.actor(PARENT, "WaitingForApproval", "Reviewer", "app")["children"]
        n = child["name"]
        assert json.loads(cli("composition", "describe", PARENT, "--uid", parent, "-o", "json"))["uid"] == parent
    else:
        n = "compose-clean"
        template = yaml.safe_load((ROOT / "website/static/examples/quickstart/stack.yaml").read_text())
        template["apiVersion"] = "iacstack.io/v1beta1"
        template["metadata"].update(name=n, namespace=NS)
        template["spec"]["sourceRef"]["version"] = l.REF
        template["spec"]["workflowRef"]["name"] = "review-" + l.ENGINE
        template["spec"]["inputs"] = {"message": "initial"}
        k("-n", NS, "create", "-f", "-", data=json.dumps(template))
    identity = v.uid(n)
    gate = pending(n)
    assert gate["sequence"] == 1 and not l.data(n)
    if negatives:
        denied_decision(n, gate)
    with v.b.review_access():
        raw = cli("plan", n)
        digest = sha256(raw.encode()).hexdigest()
        assert digest == gate["approval"]["preview"]["sha256"]
        print("PASS CLI plan", PROFILE, identity, gate["workflowUID"], digest)
        cli("approve", n, "--plan-id", gate["approval"]["planID"])
    x = l.done(n)
    assert x["workflowUID"] == gate["workflowUID"] and x["acceptedApproval"]["decision"] == "Approve"
    assert v.uid(n) == identity and l.data(n) == "initial" and x["sequence"] == 1
    assert get(v.b.native(), x["workflow"], EXEC)["metadata"]["uid"] == x["workflowUID"]
    assert "executionHistory" not in get("iacstack", n)["status"]
    for extra in ([[], ["--legacy"]] if PROFILE == "direct" else [[]]):
        rendered = json.loads(cli("status", n, "-o", "json", *extra))
        assert x["workflowUID"] in json.dumps(rendered)
    print("PASS CLI read decision native effect", PROFILE, identity, x["workflowUID"], l.snap(n)[0], x["closure"])
    if composition:
        assert c.phase(PARENT, "Ready")["template"]["commit"] == cfg["composition"]["sources"][0]["commit"]
        assert c.members(parent) == {n: identity}
        if negatives:
            revoked_creation(cfg, doc, n)
        c.as_user("operator", "delete", c.PARENT, PARENT, "--wait=false")
        wait(lambda: not k("-n", NS, "get", c.PARENT, PARENT, "--ignore-not-found", "-o", "name").stdout)
        assert get("iacstack", n)["spec"]["suspend"] and l.data(n) == "initial"
        print("PASS CLI parent removed, retained child suspended", parent, identity)
    else:
        k("-n", NS, "delete", "iacstack", n, "--timeout=90s")
        assert not k("-n", NS, "get", "iacstack", n, "--ignore-not-found", "-o", "name").stdout
        print("PASS CLI direct removed", identity)

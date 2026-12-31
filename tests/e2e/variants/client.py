"""Use the 0.8.5 web example with pinned local data and a CLI-independent reader."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

import yaml
import composition as c
import lab as l
import live as v
import parents
from rfc_kind import NS, apply, command, get, install, k, run, wait

API = f"/apis/iacstack.io/v1alpha1/namespaces/{NS}/iacstackcompositions"
ROOT = l.D / "requests"


def customize(package, entry, row):
    if entry["name"] != "bundle":
        return
    text = Path("website/content/docs/labs/web-server.md").read_text()
    assert "0.8.5" in text
    docs = [yaml.safe_load(b) for b in re.findall(r"```yaml\n(.*?)```", text, re.S)
            if "kind: IaCStack\n" in b and "name: web-" in b]
    assert len(docs) == 3
    source = package["stacks"][0]["spec"]["sourceRef"]
    children = []
    for doc in docs:
        name, spec = doc["metadata"]["name"], doc["spec"]
        spec.update(workflowRef=dict(name=l.ENGINE), sourceRef=source)
        spec.pop("executionData", None)
        children.append(dict(id=name, spec=spec, bindings=[dict(parameter="message", input="message")]))
    package["stacks"] = children
    row["childIDs"] = [s["id"] for s in children]
    row["dependencies"] = {"web-ec2": ["web-vpc"], "web-nginx": ["web-ec2"]}
    print("profile", row["childIDs"], sha256(text.encode()).hexdigest(), l.REF)


def permission(user, name, rules):
    apply(l.obj("Role", name, NS, l.RBAC, rules=rules),
          l.obj("RoleBinding", name, NS, l.RBAC,
                roleRef=dict(apiGroup=l.RBAC.split("/")[0], kind="Role", name=name),
                subjects=[dict(kind="User", name=user, apiGroup=l.RBAC.split("/")[0])]))


def allowed(caps, rev, now):
    until = datetime.fromisoformat(caps["readyUntil"].replace("Z", "+00:00"))
    return (caps["controllerVersion"] == "v0.9.0" and caps.get("composition") == "v1alpha1"
            and caps.get("catalog") == "v1" and caps.get("history") == "disabled" and caps.get("outputContracts") == "v2" and caps["configRevision"] == rev
            and now < until <= now + timedelta(seconds=181))


def requests():
    permission(c.WRITER, "offering", [dict(apiGroups=[""], resources=["configmaps"], verbs=["get"],
                                          resourceNames=[c.AUDIENCE, "iacstack-capabilities"])])

    def config(name, key):
        return json.loads(json.loads(c.as_user(c.WRITER, "get", "cm", name, "-o", "json"))["data"][key])

    index = config(c.AUDIENCE, "catalog.json")
    caps = config("iacstack-capabilities", "capabilities.json")
    rev, now = index["configRevision"], datetime.now(timezone.utc)
    assert allowed(caps, rev, now)
    assert not allowed({k:v for k,v in caps.items() if k != "history"}, rev, now)
    print("CAPABILITIES_V1", json.loads(c.as_user(c.WRITER, "get", "cm", "iacstack-capabilities", "-o", "json"))["data"]["capabilities.json"])
    assert not allowed(caps, rev, now + timedelta(minutes=4))
    assert not allowed(dict(caps, composition="disabled"), rev, now)
    assert not allowed(caps, "stale-revision", now)
    offer = next(r for r in index["entries"] if r["name"] == "bundle")
    ref = {key: offer[key] for key in ("name", "version", "digest")}
    base = dict(apiVersion="iacstack.io/v1alpha1", kind="IaCStackComposition",
                spec=dict(templateRef=ref, suspend=False, parameters=dict(message="served-by-kind")))
    gitops = dict(base, metadata=dict(namespace=NS, name="from-git"))
    direct = dict(base, metadata=dict(namespace=NS, name="from-api"))
    denied = k("--as", "squad-b", "get", "--raw", API, fail=False)
    assert denied.returncode and "Forbidden" in denied.stderr
    denied = k("--as", "squad-b", "-n", NS, "get", "cm", c.AUDIENCE, fail=False)
    assert denied.returncode and "Forbidden" in denied.stderr
    assert not get(c.PARENT)["items"]
    ROOT.mkdir()
    (ROOT / "parent.yaml").write_text(yaml.safe_dump(gitops))

    def git(*args):
        return command("git", "-C", str(ROOT), *args).stdout.strip()

    git("init", "-q")
    git("add", "parent.yaml")
    git("-c", "user.name=lab", "-c", "user.email=lab@example.invalid", "commit", "-qm", "desired")
    synced = git("show", "HEAD:parent.yaml")
    c.as_user(c.WRITER, "apply", "--server-side", "--field-manager=kind-gitops", "-f", "-", data=synced)
    assert yaml.safe_load(synced)["spec"] == direct["spec"]
    attempts = []

    def submit(doc):
        attempts.append(doc["metadata"]["name"])
        return k("--as", c.WRITER, "create", "--raw", API, "-f", "-", data=json.dumps(doc), fail=False)

    # Separate conflict control. Do not retry a submission with an uncertain acknowledgement.
    conflict = submit(gitops)
    assert conflict.returncode and "AlreadyExists" in conflict.stderr
    assert submit(direct).returncode == 0
    # Only a named GET supplies the server identity to the client.
    ids = {}
    for name in ("from-api", "from-git"):
        obj = json.loads(c.as_user(c.WRITER, "get", "--raw", API + "/" + name))
        assert obj["spec"] == base["spec"]
        ids[name] = obj["metadata"]["uid"]
    assert len(set(ids.values())) == 2 and len(get(c.PARENT)["items"]) == 2
    assert attempts == ["from-git", "from-api"]
    print("PASS raw client 403 409 stale expiry GET", git("rev-parse", "HEAD"), ids, ref["digest"])
    return ids, direct


def verify(ids, commit):
    specs = []
    all_children = set()
    for name, uid in ids.items():
        st = c.phase(name, "Ready", 360)
        assert st["template"]["commit"] == commit
        records = {r["id"]: r for r in st["children"]}
        assert len(records) == 3 and len(c.members(uid)) == 3
        aliases = {r["name"]: key for key, r in records.items()}
        normalized = {}
        for key, record in records.items():
            child = record["name"]
            obj = get("iacstack", child)
            assert obj["metadata"]["uid"] == record["uid"] and record["uid"] not in all_children
            all_children.add(record["uid"])
            spec = deepcopy(obj["spec"])
            for ref in spec.get("inputRefs", {}).values():
                ref["stack"] = aliases[ref["stack"]]
            for dep in spec.get("dependsOn", []):
                dep["name"] = aliases[dep["name"]]
            normalized[key] = spec
            x = run(child)
            assert x["resolvedSource"]["reference"] == l.REF and x["sequence"] == 1
            assert l.data(child) == "served-by-kind"
            assert "executionHistory" not in obj["status"] and x["composition"]["uid"] == uid
            values = x["intent"]["inputs"]
            for input_key, ref in spec.get("inputRefs", {}).items():
                source = get("iacstack", records[ref["stack"]]["name"])
                pub = source["status"]["outputPublication"]
                provenance = x["intent"]["inputRefProvenance"][input_key]
                assert values[input_key] == source["status"]["outputs"][ref["output"]]
                assert pub["state"] == "Fresh" and pub["uid"] == source["metadata"]["uid"]
                assert all(provenance[k] == pub[k] for k in
                           ("uid", "generation", "revision", "sequence", "workflowUID", "intentHash", "sha256"))
            if key == "web-ec2":
                assert values["security_group_ids"] == ["group-web", "group-admin"]
                assert values["vpc_id"] == "local-network" and values["subnet_id"] == "local-subnet"
            if key == "web-nginx":
                assert values["host_vars"] == dict(address="127.0.0.1", enabled=True, port=80)
                assert values["instance_id"] == "local-machine" and values["listen_port"] == 80
                pod = "site-" + name
                apply(l.obj("Pod", pod, l.TARGET, "v1", spec=dict(
                    automountServiceAccountToken=False,
                    containers=[dict(name="nginx", image="nginx:1.28-alpine",
                                     volumeMounts=[dict(name="page", mountPath="/usr/share/nginx/html", readOnly=True)])],
                    volumes=[dict(name="page", configMap=dict(name=child, items=[dict(key="message", path="index.html")]))])))
                k("-n", l.TARGET, "wait", "pod/" + pod, "--for=condition=Ready", "--timeout=100s")
                wait(lambda: k("-n", l.TARGET, "exec", pod, "--", "wget", "-qO-", "http://127.0.0.1/",
                               fail=False).stdout.strip() == "served-by-kind")
            print("admitted", name, key, record["uid"], x["workflowUID"], x["intentHash"])
        specs.append(normalized)
    assert len(all_children) == 6 and specs[0] == specs[1]
    print("PASS typed two destinations HTTP", sha256(json.dumps(specs[0], sort_keys=True).encode()).hexdigest())


def revoke(cfg, ids, direct):
    name = "from-api"
    frozen = c.members(ids[name])
    cfg["composition"]["grants"]["team"]["update"]["users"] = ["replacement"]
    install(cfg)
    c.change(name, dict(suspend=True), deny="No grant")
    assert c.members(ids[name]) == frozen and all(run(n)["sequence"] == 1 for n in frozen)
    print("PASS grant revoked", ids[name])
    c.as_user("operator", "delete", c.PARENT, name, "--wait=false")
    wait(lambda: not k("-n", NS, "get", c.PARENT, name, "--ignore-not-found", "-o", "name").stdout)
    replacement = deepcopy(direct)
    replacement["spec"]["suspend"] = True
    c.create(replacement)
    uid = json.loads(c.as_user(c.WRITER, "get", "--raw", API + "/" + name))["metadata"]["uid"]
    assert uid not in ids.values() and all(run(n)["sequence"] == 1 for n in frozen)
    print("PASS UID mismatch stop", ids[name], uid)
    k("delete", "validatingadmissionpolicybinding", "production-candidate-platform")
    lost = deepcopy(replacement)
    lost["metadata"]["name"] = "no-policy"
    c.create(lost)
    st = wait(lambda: (s := c.state("no-policy")).get("reason") == "AdmissionUnavailable" and s)
    assert st["phase"] == "Blocked" and not st.get("children")
    assert not c.members(get(c.PARENT, "no-policy")["metadata"]["uid"])
    print("PASS no policy blocked reconciliation", st["nextAction"]["actor"])


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, customize)
    ids, direct = requests()
    checks = [v.test_case(verify, ids, commit)]
    if all(checks):
        checks.append(v.test_case(revoke, cfg, ids, direct))
    assert all(checks)

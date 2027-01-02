"""Exercise the optional API, the installed admission policy and real child effects."""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import os

import lab as l
from rfc_kind import NS, apply, cli, command, get, install, k, run, wait

PARENT = "iacstackcomposition"
AUDIENCE = "lab-public"
ROOT = "/var/local/catalog-fixture"
NODE = l.LAB + "-control-plane"
WRITER = "system:serviceaccount:" + NS + ":submitter"
TEAM = [WRITER, "operator", "other-team"]


def catalog(cfg):
    path = l.D / "catalog-source"
    path.mkdir()
    entries, public = [], []
    for name, children in [("single", ["app"]), ("pair", ["net", "app"]),
                           ("bundle", ["net", "app", "web", "db", "edge", "jobs"])]:
        params = dict(message=dict(type="string", required=True))
        stacks = []
        for child in children:
            spec = dict(sourceRef=dict(repository="https://github.com/iacstack/iac-stack-controller.git",
                                       version=l.REF, path="website/static/examples/quickstart/module"),
                        workflowRef=dict(name=l.ENGINE), lifecycle=dict(deletionPolicy="Destroy"))
            if child != children[0]:
                spec["dependsOn"] = [dict(name="net")]
            stacks.append(dict(id=child, spec=spec, bindings=[dict(parameter="message", input="message")]))
        data = json.dumps(dict(apiVersion="catalog.iacstack.io/v1", name=name, version="1.0.0",
                               parameters=params, stacks=stacks), sort_keys=True).encode()
        file = "catalog/" + name + "/1.0.0/template.yaml"
        (path / file).parent.mkdir(parents=True)
        (path / file).write_bytes(data)
        ref = dict(name=name, version="1.0.0", digest="sha256:" + hashlib.sha256(data).hexdigest())
        entries.append(dict(ref, path=file, namespace=NS, visibility=[AUDIENCE],
                            consumeGrant="team", workflows=[l.ENGINE], allowDestroy=True))
        public.append(dict(ref, parameters=params, childIDs=children,
                           dependencies={c: ["net"] for c in children[1:]}))

    def git(*args):
        return command("git", "-C", str(path), *args).stdout.strip()

    git("init", "-q")
    git("add", "catalog")
    git("-c", "user.name=kind", "-c", "user.email=kind@example.invalid", "commit", "-qm", "packages")
    commit = git("rev-parse", "HEAD")
    command("docker", "exec", NODE, "mkdir", "-p", ROOT)
    cfg.update(configRevision="catalog-" + os.environ["CANDIDATE"][:12],
               composition=dict(enabled=True, sources=[dict(id="lab", mode="Mounted",
                                root="/catalog/lab", commit=commit, entries=entries)],
                                grants=dict(team=dict(create=dict(users=[WRITER]), update=dict(users=[WRITER]),
                                            delete=dict(users=["operator"]), destroy=dict(users=["operator"]))),
                                mounts=[dict(name="catalog", mountPath="/catalog/lab")],
                                volumes=[dict(name="catalog", hostPath=dict(path=ROOT, type="Directory"))]))
    k("apply", "-f", "charts/iacstack-controller/optional/iacstackcomposition.yaml")
    index = dict(schema="iacstack.io/catalog/v1", configRevision=cfg["configRevision"], entries=public)
    apply(l.obj("ConfigMap", AUDIENCE, NS, "v1", data={"catalog.json": json.dumps(index)}),
          l.obj("ServiceAccount", "submitter", NS, "v1"),
          l.obj("Role", "authors", NS, l.RBAC, rules=[
              dict(apiGroups=["iacstack.io"], resources=["iacstackcompositions", "iacstacks"],
                   verbs=["get", "create", "patch", "delete"])]),
          l.obj("RoleBinding", "authors", NS, l.RBAC,
                roleRef=dict(apiGroup=l.RBAC.split("/")[0], kind="Role", name="authors"),
                subjects=[dict(kind="User", name=name, apiGroup=l.RBAC.split("/")[0]) for name in TEAM]))
    install(cfg)

    def available():
        caps = json.loads(get("cm", "iacstack-capabilities").get("data", {}).get("capabilities.json", "{}"))
        return caps.get("composition") == "v1beta1" and caps["configRevision"] == cfg["configRevision"]

    wait(available, 110)
    print("PASS capability discovery", commit)
    return commit


def as_user(user, *args, data=None, deny=None):
    p = k("--as", user, "-n", NS, *args, data=data, fail=False)
    if deny:
        assert p.returncode and deny in p.stderr
        return
    if p.returncode:
        print("admission", args[0], next((reason for reason in ("No grant", "identity", "Forbidden",
              "Invalid", "AlreadyExists", "error evaluating") if reason in p.stderr), "other"))
    assert not p.returncode
    return p.stdout


def generate(name, template):
    common = ["--catalog", AUDIENCE, "--version", "1.0.0"]
    ref = json.loads(cli("catalog", "describe", template, *common, "-o", "json"))
    params, file = l.D / "parameters.json", l.D / "request.json"
    params.write_text(json.dumps(dict(message="initial")))
    doc = json.loads(cli("composition", "generate", name, "--template", template, *common,
                         "--parameters-file", str(params), "-o", "json"))
    assert doc["apiVersion"] == "iacstack.io/v1beta1" and doc["kind"] == "IaCStackComposition"
    file.write_text(json.dumps(doc))
    view = json.loads(cli("composition", "preview", "-f", str(file), "--catalog", AUDIENCE, "-o", "json"))
    assert view["templateRef"]["digest"] == ref["digest"] and view["items"] == ref["childIDs"]
    return doc


def create(doc, who=WRITER, deny=None):
    return as_user(who, "create", "-f", "-", "--validate=strict", "-o", "json", data=json.dumps(doc), deny=deny)


def change(name, spec, user=WRITER, deny=None):
    return as_user(user, "patch", PARENT, name, "--type=merge", "-p", json.dumps(dict(spec=spec)), deny=deny)


def state(name):
    return get(PARENT, name).get("status", {})


def phase(name, wanted, timeout=240):
    def observed():
        obj = get(PARENT, name)
        st = obj.get("status", {})
        return st.get("phase") == wanted and st["observedGeneration"] == obj["metadata"]["generation"] and st
    return wait(observed, timeout)


def members(identity):
    return {x["metadata"]["name"]: x["metadata"]["uid"] for x in get("iacstack")["items"]
            if x["metadata"].get("annotations", {}).get("iacstack.io/composition-uid") == identity}


def ready(name, identity, commit, count, message="initial"):
    st = phase(name, "Ready")
    actual = members(identity)
    assert len(actual) == count and st["template"]["commit"] == commit
    assert {x["name"]: x["uid"] for x in st["children"]} == actual
    for child in actual:
        stack = get("iacstack", child)
        x = stack["status"]["execution"]
        assert stack["spec"]["sourceRef"]["version"] == l.REF and x["resolvedSource"]["reference"] == l.REF
        assert stack["spec"]["workflowRef"]["name"] == l.ENGINE and l.data(child) == message
        assert x["closure"] == "Confirmed" and x["reason"] == "Verified"
        print("child", child, actual[child], x["workflowUID"], x["sequence"])
    assert st["counts"]["Ready"] == count
    return {x["id"]: x["name"] for x in st["children"]}


def lifecycle(commit):
    name = "service"
    single = generate(name, "single")
    other = deepcopy(single)
    other["spec"]["templateRef"]["digest"] = "sha256:" + "0" * 64
    create(other, deny="No grant")
    create(single, "other-team", deny="No grant")
    assert not get(PARENT)["items"]
    # Simulate lost client acknowledgement by discarding stdout and reading back.
    create(single)
    identity = get(PARENT, name)["metadata"]["uid"]
    create(single, deny="AlreadyExists")
    wait(lambda: state(name).get("reason") == "PinUnavailable", 75)
    assert not members(identity)
    command("docker", "cp", str(l.D / "catalog-source" / "catalog"), NODE + ":" + ROOT)
    child = ready(name, identity, commit, 1)["app"]
    as_user(WRITER, "patch", "iacstack", child, "--type=merge", "-p", '{"spec":{"suspend":true}}',
            deny="Reserved child identity")
    change(name, dict(suspend=True))
    phase(name, "Suspended")
    change(name, dict(parameters=dict(message="edited"), suspend=False))
    assert ready(name, identity, commit, 1, "edited")["app"] == child
    assert run(child)["sequence"] == 2
    assert run(child)["composition"]["uid"] == identity
    assert "executionHistory" not in get("iacstack", child)["status"]
    frozen = l.snap(child)
    as_user("operator", "delete", PARENT, name, "--wait=false")
    # The author can GET this resource, but cannot list or watch the namespace.
    wait(lambda: not as_user("operator", "get", PARENT, name, "--ignore-not-found", "-o", "name").strip(), 100)
    retained = get("iacstack", child)
    assert retained["spec"]["suspend"] and not retained["spec"]["lifecycle"]["destroy"]
    assert retained["metadata"]["annotations"]["iacstack.io/composition-retained"] == "true"
    assert run(child)["sequence"] == 2 and l.snap(child) == frozen
    create(single)
    again = get(PARENT, name)["metadata"]["uid"]
    assert identity != again and ready(name, again, commit, 1)["app"] != child
    replacement = ready(name, again, commit, 1)["app"]
    assert run(replacement)["composition"]["uid"] == again and run(replacement)["sequence"] == 1
    cli("composition", "describe", name, "--uid", identity, "-o", "json", reject=True)
    cli("composition", "history", name, reject=True)
    print("PASS admission pin-recovery edit retain UID-isolation", identity, again)


def teardown(commit):
    name = "two-tier"
    create(generate(name, "pair"))
    identity = get(PARENT, name)["metadata"]["uid"]
    pair = ready(name, identity, commit, 2)
    td = dict(teardown=dict(mode="Destroy", parentUID=identity, renderDigest=state(name)["renderDigest"]))
    change(name, td, deny="No grant")
    app, net = pair["app"], pair["net"]
    def claimed(child):
        st = l.status(child)
        execution = st.get("execution", {})
        return (execution.get("sequence") == 2 and execution.get("workflowUID")
                and execution["workflowUID"] == st.get("claim", {}).get("workflowUID"))

    l.control(net, "claimed")
    try:
        l.control(app, "claimed")
        try:
            change(name, td, "operator")
            wait(lambda: claimed(app))
            assert run(net)["sequence"] == 1 and l.data(net) == l.data(app) == "initial"
            as_user("operator", "delete", PARENT, name, "--wait=false", deny="No grant")
        finally:
            l.control(app, "run")
        wait(lambda: claimed(net))
        assert run(app)["closure"] == "Confirmed" and run(app)["reason"] == "Verified"
        assert not l.cm(app) and l.data(net) == "initial"
    finally:
        l.control(net, "run")
    phase(name, "Destroyed")
    for child in (app, net):
        x = run(child)
        assert x["sequence"] == 2 and x["reason"] == "Verified" and x["closure"] == "Confirmed"
        assert x["intent"]["operation"] == "destroy" and not l.cm(child)
        print("destroy", child, x["workflowUID"])
    # The terminal stamp is RFC3339, while reservation uses RFC3339Nano.
    # A fractional timestamp sorts before the same whole second ending in Z.
    finished, scheduled = run(app)["finishedAt"], run(net)["scheduledAt"]
    print("destroy order", finished, scheduled)
    assert datetime.fromisoformat(finished) <= datetime.fromisoformat(scheduled)
    print("PASS reverse-teardown", identity)


def bundle(commit, replace_leader):
    name = "six"
    doc = generate(name, "bundle")
    doc["spec"]["suspend"] = True
    # Quota admission fails the fourth CREATE even when each preflight dry-run fits.
    key = "count/iacstacks.iacstack.io"
    total = len(get("iacstack")["items"])
    quota = "partial-bundle"
    apply(l.obj("ResourceQuota", quota, NS, "v1", spec=dict(hard={key: str(total + 3)})))
    try:
        wait(lambda: get("resourcequota", quota).get("status", {}).get("used", {}).get(key) == str(total))
        create(doc)
        identity = get(PARENT, name)["metadata"]["uid"]
        partial = wait(lambda: (m := members(identity)) and len(m) == 3 and m)
        wait(lambda: get("resourcequota", quota)["status"]["used"][key] == str(total + 3))
        replace_leader()
        assert members(identity) == partial and state(name)["phase"] != "Ready"
        assert all(get("iacstack", n)["spec"]["suspend"] and not run(n) for n in partial)
        print("quota stopped after three", identity, sorted(partial.values()))
    finally:
        k("-n", NS, "delete", "resourcequota", quota)
    st = phase(name, "Suspended")
    before = members(identity)
    assert len(before) == 6 and partial.items() <= before.items() and all(not run(n) for n in before)
    net = next(x["name"] for x in st["children"] if x["id"] == "net")
    l.control(net, "claimed")
    try:
        change(name, dict(suspend=False))
        active = l.ready_claim(net)
        replace_leader()
        assert l.ready_claim(net) == active and state(name)["phase"] != "Ready"
        assert all(not l.data(n) for n in before)
    finally:
        l.control(net, "run")
    ready(name, identity, commit, 6)
    assert members(identity) == before and all(run(n)["sequence"] == 1 for n in before)
    print("PASS six-child dependency barrier failover", identity)

"""Black-box extension tests. No writes to status or generation of native results."""
import json
import os
from pathlib import Path
import sys
import traceback

import yaml

sys.path.insert(0, str(Path("tests/e2e/parity").resolve()))
import benchmark as b
import lab as l
import composition
from rfc_kind import NS, EXEC, apply, cli, command, get, install, k, patch, run, status, wait

b.DRIVER = os.environ["DRIVER"]
l.ENGINE = os.environ["PARITY_BINARY"]
ARGO = b.DRIVER == "argo"
D = l.D
VERSION = "0.8.7"
PREVIOUS = "2fea7118718dfc63e09d5a1c9036b98c8c3d29af"


def uid(name):
    return get("iacstack", name)["metadata"]["uid"]


def leader():
    return get("lease", "iacstack-controller.iacstack.io")["spec"].get("holderIdentity", "").split("_")[0]


def replace_leader():
    old = leader()
    k("-n", NS, "delete", "pod", old, "--wait=false")
    other = wait(lambda: (pod := leader()) and pod != old and pod, 70)
    print("leader", old, other)


def upgrade(cfg):
    image = "ghcr.io/iacstack/iacstack-controller:v" + VERSION
    command("docker", "pull", image)
    info = json.loads(command("docker", "image", "inspect", image).stdout)[0]
    assert info["Config"]["Labels"]["org.opencontainers.image.revision"] == PREVIOUS
    node = l.LAB + "-control-plane"
    command("docker", "exec", node, "crictl", "pull", image)
    pulled = json.loads(command("docker", "exec", node, "crictl", "inspecti", image).stdout)
    assert pulled["status"]["id"] == info["Id"]
    chart = "iacstack-controller"
    command("helm", "pull", "oci://ghcr.io/iacstack/charts/" + chart,
            "--version", VERSION, "--untar", "--destination", str(D))
    old = D / chart
    assert str(yaml.safe_load((old / "Chart.yaml").read_text())["version"]) == VERSION
    print("previous", PREVIOUS, info["Id"])
    source = "compose-upgrade"

    def deploy_old():
        k("apply", "-f", str(old / "crds"))
        values = dict(cfg, image=dict(pullPolicy="Never", tag="v" + VERSION))
        command("helm", "upgrade", "candidate", str(old), "-n", NS, "--reset-values",
                "--wait", "-f", "-", data=yaml.safe_dump(values))
        assert get("deployment", "candidate")["spec"]["template"]["spec"]["containers"][0]["image"] == image

    deploy_old()
    l.new(source)
    first = l.done(source)
    assert l.data(source) == "baseline"
    identity = uid(source)
    original = b.state_items([source])[source]
    l.control(source, "claimed")
    try:
        patch(source, inputs=dict(message="next"))
        active = wait(lambda: (v := status(source).get("claim", {}).get("workflowUID")) and v != first["workflowUID"] and v)
        assert active != first["workflowUID"] and l.data(source) == "baseline"
        k("apply", "-f", "config/crd")
        install(cfg)
        assert uid(source) == identity and l.ready_claim(source) == active
        assert b.state_items([source])[source] == original
    finally:
        l.control(source, "run")
    final = l.done(source, first["sequence"])
    assert final["sequence"] == 2 and final["workflowUID"] == active
    observed = b.state_items([source])[source]
    assert observed["message"] == l.data(source) == "next" and observed["serial"] > original["serial"]
    assert all(original[key] == observed[key] for key in ("lineage", "uid", "target"))
    deploy_old()
    assert uid(source) == identity and run(source)["workflowUID"] == active
    k("apply", "-f", "config/crd")
    install(cfg)
    assert b.state_items([source])[source] == observed and run(source)["sequence"] == 2
    print("PASS active-upgrade compatible-rollback", identity, active, observed["serial"])


def features(cfg):
    if ARGO:
        apply(l.obj("ServiceAccount", "checker", EXEC, "v1", automountServiceAccountToken=False),
              l.obj("ServiceAccount", "check-executor", EXEC, "v1"),
              dict(apiVersion="v1", kind="Secret", type="kubernetes.io/service-account-token",
                   metadata=dict(name="check-executor.service-account-token", namespace=EXEC,
                                 annotations={"kubernetes.io/service-account.name": "check-executor"})))
        l.grant(EXEC, "check-results", "check-executor",
                [dict(apiGroups=["argoproj.io"], resources=["workflowtaskresults"], verbs=["create", "patch"])])
        alias = next(w for w in cfg["workflows"] if w["name"] == l.ENGINE)
        alias["check"] = dict(image=l.RUNNER, serviceAccountName="checker",
                              executorServiceAccountName="check-executor",
                              serviceAccountUID=get("sa", "checker", EXEC)["metadata"]["uid"])
    cfg.update(configRevision="outputs-" + os.environ["CANDIDATE"][:12],
               history=dict(enabled=True, maxEntries=2),
               outputContracts=dict(enabled=True, checkerImages=[l.RUNNER]))
    install(cfg)


def receipts(name, *args):
    return json.loads(cli("history", name, "--receipts", "-o", "json", "--limit", "1", *args))


def downstream(names):
    return (b.state_items(names), {n: (l.snap(n), run(n)["sequence"], run(n)["workflowUID"],
                                       status(n).get("claim")) for n in names})


def outputs():
    producer = "compose-source"
    db, compute, leaf = names = ["compose-db", "compose-compute", "compose-leaf"]
    l.new(producer, value="one:alpha:1", outputs=["db", "db_list", "compute"])
    first = l.done(producer)
    ev = status(producer)["outputContractV2"]
    assert ev["comparison"] == "Baseline" and ev["producerUID"] == uid(producer)
    assert ev["resolvedRevision"] == l.REF and ev["workflowUID"] == first["workflowUID"]
    for name, parent, keys in [(db, producer, ["db", "db_list"]), (compute, producer, ["compute"]),
                               (leaf, db, ["db"])]:
        l.new(name, dependsOn=[dict(name=parent, checkOnOutputChange=True, checkOutputKeys=keys)])
    for n in names:
        l.done(n)
    before = downstream(names)
    patch(producer, inputs=dict(message="one:alpha:2"))
    second = l.done(producer, 1)
    assert status(producer)["outputContractV2"]["comparison"] == "Unchanged"
    assert not get("iacstackcheckrequests")["items"]
    page = receipts(producer)
    cursor = page["nextCursor"]
    assert receipts(producer, "--continue", cursor)["items"][0]["ordinal"] == 1
    l.control(producer, "claimed")
    try:
        patch(producer, inputs=dict(message="two:alpha:3"))
        active = wait(lambda: (v := status(producer).get("claim", {}).get("workflowUID")) and v != second["workflowUID"] and v)
        assert second["workflowUID"] != active
        replace_leader()
        assert l.ready_claim(producer) == active and l.data(producer) == "one:alpha:2"
    finally:
        l.control(producer, "run")
    last = l.done(producer, 2)
    assert last["workflowUID"] == active and last["sequence"] == 3
    ev = status(producer)["outputContractV2"]
    assert ev["comparison"] == "Changed" and ev["workflowUID"] == active
    assert {x["key"]: x["change"] for x in ev["entries"]} == {
        "db": "Changed", "db_list": "Changed", "compute": "Unchanged"}
    print("PASS output-comparison failover", active, ev["eventDigest"])
    q = wait(lambda: next((q for q in get("iacstackcheckrequests")["items"]
                           if q.get("status", {}).get("phase") in ("Succeeded", "Failed", "Blocked", "Rejected")), None))
    assert q["status"]["reason"] == "ChangesDetected" and q["spec"]["stackRef"]["uid"] == uid(db)
    up = q["spec"]["upstream"]
    assert up["version"] == "v2" and up["sha256"] == ev["eventDigest"] and up["workflowUID"] == active
    check = get(b.native(), q["status"]["workflow"], EXEC)
    assert q["status"]["workflowUID"] == check["metadata"]["uid"]
    expected = {db: "Affected", compute: "Unchanged", leaf: "Possible"}
    wait(lambda: {x["name"]: x["assessment"] for x in json.loads(
        cli("impact", producer, "--outputs", "-o", "json"))["items"]} == expected, 60)
    assert downstream(names) == before and len(get("iacstackcheckrequests")["items"]) == 1
    print("PASS selective-check no-transitive-mutation", q["metadata"]["uid"], q["status"]["workflowUID"])
    cli("history", producer, "--receipts", "--continue", cursor, "--limit", "1", "-o", "json", reject=True)
    page = receipts(producer)
    older = receipts(producer, "--continue", page["nextCursor"])
    assert [x["items"][0]["ordinal"] for x in (page, older)] == [3, 2] and not older.get("nextCursor")
    assert len(status(producer)["executionHistory"]["items"]) == 2
    print("PASS bounded-history cursor-invalidation", ev["producerUID"])


def test_case(fn, *args):
    print("BEGIN", fn.__name__)
    try:
        fn(*args)
        return True
    except Exception as exc:
        # No requests, raw logs, state, exception text or command lines in CI.
        print("FAIL", fn.__name__, type(exc).__name__,
              [(Path(x.filename).name, x.lineno) for x in traceback.extract_tb(exc.__traceback__)])
        categories = ("NotFound", "Forbidden", "conflict", "Invalid", "unknown flag", "failed to pull",
                      "timed out", "timeout at line", "template:", "capabilities", "schema", "PageChanged",
                      "incompatible", "already exists", "Unauthorized", "cannot patch", "field manager")
        print("category", [c for c in categories if c in str(exc)])
        for pod in get("pod", namespace=EXEC)["items"]:
            for cs in pod.get("status", {}).get("containerStatuses", []):
                stopped = cs.get("state", {}).get("terminated", {})
                if stopped.get("exitCode", 0):
                    print("exit", pod["metadata"]["name"], cs["name"], stopped["exitCode"])
        for item in get("iacstack")["items"]:
            st = item.get("status", {})
            print(item["metadata"]["name"], st.get("execution", {}).get("reason"),
                  [(c["type"], c.get("reason")) for c in st.get("conditions", [])])
        for resource in ("iacstackcomposition", "iacstackcheckrequest"):
            p = k("-n", NS, "get", resource, "-o", "json", fail=False)
            if not p.returncode:
                for obj in json.loads(p.stdout)["items"]:
                    st = obj.get("status", {})
                    print(resource, obj["metadata"]["name"], st.get("phase"), st.get("reason"))
        for policy in get("validatingadmissionpolicies")["items"]:
            if policy["metadata"]["name"] == "production-candidate-platform":
                st = policy.get("status", {})
                print("policy", policy["metadata"]["generation"], st.get("observedGeneration"),
                      len(st.get("typeChecking", {}).get("expressionWarnings", [])))
        return False


def main():
    assert k("config", "current-context").stdout.strip() == "kind-" + l.LAB
    print("subject", os.environ["CANDIDATE"], b.DRIVER, l.ENGINE, l.REF, l.RUNNER)
    if ARGO:
        b.setup()
    cfg = json.loads(command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout)
    passed = test_case(upgrade, cfg)
    k("apply", "-f", "config/crd")
    assert test_case(features, cfg)
    passed &= test_case(outputs)
    if l.ENGINE == "terraform":
        import ansible
        from copy import deepcopy
        passed &= test_case(ansible.exercise, deepcopy(cfg))
    if test_case(composition.catalog, cfg):
        commit = cfg["composition"]["sources"][0]["commit"]
        passed &= test_case(composition.lifecycle, commit)
        passed &= test_case(composition.teardown, commit)
        passed &= test_case(composition.bundle, commit, replace_leader)
    else:
        passed = False
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Black-box extension tests. No writes to status or generation of native results."""
import json
import os
from pathlib import Path
import sys
import traceback
import re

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


def served_objects(stack):
    crds = sorted(Path("config/crd").glob("*.yaml"))
    assert len(crds) == 7
    ids = {}
    for path in crds:
        crd = get("crd", yaml.safe_load(path.read_text())["metadata"]["name"])
        assert crd["status"]["storedVersions"] == ["v1alpha1"]
        plural = crd["spec"]["names"]["plural"]
        assert {v["name"] for v in crd["spec"]["versions"] if v["served"]} == {"v1alpha1", "v1beta1"}
        ids[plural] = crd["metadata"]["uid"]
    snapshots = []
    for version in ("v1alpha1", "v1beta1"):
        path = "/apis/iacstack.io/" + version
        catalog = json.loads(k("get", "--raw", path).stdout)
        assert set(ids) <= {v["name"] for v in catalog["resources"]}
        item = json.loads(k("get", "--raw", path + "/namespaces/" + NS + "/iacstacks/" + stack).stdout)
        snapshots.append((item["metadata"]["uid"], item["status"]["execution"]["workflowUID"]))
    assert snapshots[0] == snapshots[1]
    return ids


def guarded(old, cfg, refusal=False):
    # Disposable cluster, no external writers. Pause the only controller
    # installation and keep the pause across both inventory passes.
    replicas = str(get("deployment", "candidate")["spec"]["replicas"])
    k("-n", NS, "scale", "deployment/candidate", "--replicas=0")
    try:
        def drained():
            dep = get("deployment", "candidate")
            return (dep["status"].get("observedGeneration") == dep["metadata"]["generation"]
                    and not dep["status"].get("replicas") and not any(
                        row["metadata"]["name"].startswith("candidate-") for row in get("pods")["items"]))
        wait(drained, 120)
        before = get("deployment", "candidate")["metadata"]["generation"]
        context = k("config", "current-context").stdout.strip()
        cluster = get("namespace", "kube-system")["metadata"]["uid"]
        result = command("python3", "scripts/downgrade-controller.py", "--chart", str(old),
                         "--cluster-uid", cluster, "--context", context, "--namespace", NS,
                         "--release", "candidate", "--exclusive", "--receipt", str(D / "inventory.json"),
                         data=yaml.safe_dump(dict(cfg, image=dict(pullPolicy="Never", tag="v" + VERSION))),
                         fail=False)
        if refusal:
            assert result.returncode == 2 and "composition still present" in result.stderr, result.stderr[-200:]
            assert get("deployment", "candidate")["metadata"]["generation"] == before
            print("PASS composition refused before Helm", before)
        else:
            assert result.returncode == 0, result.stderr[-200:]
            print("PASS guarded downgrade", cluster)
    finally:
        if refusal or not get("deployment", "candidate")["spec"]["replicas"]:
            k("-n", NS, "scale", "deployment/candidate", "--replicas=" + replicas)
            k("-n", NS, "rollout", "status", "deployment/candidate", "--timeout=120s")


def upgrade(cfg):
    image = "ghcr.io/iacstack/iacstack-controller:v" + VERSION
    command("docker", "pull", image)
    info = json.loads(command("docker", "image", "inspect", image).stdout)[0]
    assert info["Config"]["Labels"]["org.opencontainers.image.revision"] == PREVIOUS
    node = l.LAB + "-control-plane"
    command("docker", "exec", node, "crictl", "pull", image)
    pulled = json.loads(command("docker", "exec", node, "crictl", "inspecti", image).stdout)
    # Docker may identify the multi-platform index while CRI identifies its config.
    repo = image.rsplit(":", 1)[0]
    index_ref = next(x for x in info["RepoDigests"] if x.startswith(repo + "@sha256:"))
    index = json.loads(command("docker", "buildx", "imagetools", "inspect", index_ref, "--raw").stdout)
    digest, = [item["digest"] for item in index["manifests"]
               if item["platform"]["os"] == "linux" and item["platform"]["architecture"] == "amd64"]
    manifest = json.loads(command("docker", "buildx", "imagetools", "inspect",
                                  repo + "@" + digest, "--raw").stdout)
    assert pulled["status"]["id"] == manifest["config"]["digest"]
    print("previous image", index_ref, digest, pulled["status"]["id"])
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
    crds = served_objects(source)
    original = b.state_items([source])[source]
    l.control(source, "claimed")
    try:
        patch(source, inputs=dict(message="next"))
        active = wait(lambda: (v := status(source).get("claim", {}).get("workflowUID")) and v != first["workflowUID"] and v)
        assert active != first["workflowUID"] and l.data(source) == "baseline"
        k("apply", "-f", "config/crd")
        install(cfg)
        assert uid(source) == identity and l.ready_claim(source) == active
        assert served_objects(source) == crds
        assert b.state_items([source])[source] == original
    finally:
        l.control(source, "run")
    final = l.done(source, first["sequence"])
    assert final["sequence"] == 2 and final["workflowUID"] == active
    observed = b.state_items([source])[source]
    assert observed["message"] == l.data(source) == "next" and observed["serial"] > original["serial"]
    assert all(original[key] == observed[key] for key in ("lineage", "uid", "target"))
    guarded(old, cfg)
    assert get("deployment", "candidate")["spec"]["template"]["spec"]["containers"][0]["image"] == image
    assert uid(source) == identity and run(source)["workflowUID"] == active
    assert served_objects(source) == crds
    k("apply", "-f", "config/crd")
    install(cfg)
    assert b.state_items([source])[source] == observed and run(source)["sequence"] == 2
    assert served_objects(source) == crds
    patch(source, inputs=dict(message="after"))
    edited = l.done(source, 2)
    assert edited["sequence"] == 3 and l.data(source) == "after" and uid(source) == identity
    after = b.state_items([source])[source]
    assert after["serial"] > observed["serial"] and all(after[k] == observed[k] for k in ("lineage","uid","target"))
    print("PASS active-upgrade compatible-rollback one-edit", identity, active, observed["serial"], after["serial"])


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
               outputContracts=dict(enabled=True, checkerImages=[l.RUNNER]))
    install(cfg)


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
    assert "executionHistory" not in status(producer)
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
    assert "executionHistory" not in status(producer) and run(producer)["sequence"] == 3
    cli("history", producer, "--receipts", reject=True)
    print("PASS current execution without accumulated history", ev["producerUID"])


def test_case(fn, *args):
    print("BEGIN", fn.__module__, fn.__name__)
    try:
        fn(*args)
        return True
    except Exception as exc:
        # No requests, raw logs, state, exception text or command lines in CI.
        print("FAIL", fn.__module__, fn.__name__, type(exc).__name__,
              [(Path(x.filename).name, x.lineno) for x in traceback.extract_tb(exc.__traceback__)])
        categories = ("NotFound", "Forbidden", "conflict", "Invalid", "unknown flag", "failed to pull",
                      "timed out", "timeout at line", "template:", "capabilities", "schema", "PageChanged",
                      "incompatible", "already exists", "Unauthorized", "cannot patch", "field manager")
        print("category", [c for c in categories if c in str(exc)])
        for pod in get("pod", namespace=EXEC)["items"]:
            for cs in pod.get("status", {}).get("containerStatuses", []):
                stopped = cs.get("state", {}).get("terminated", {})
                if stopped.get("exitCode", 0):
                    pod_name = pod["metadata"]["name"]
                    # Restrict diagnostics to fixed categories. Never export the log itself.
                    tail = k("-n", EXEC, "logs", pod_name, "-c", cs["name"], "--tail=60", fail=False).stdout.lower()
                    markers = ("no space left", "resource temporarily unavailable", "failed to install provider",
                               "unable to connect", "connection refused", "rate limiter", "failed to load plugin",
                               "timeout", "killed", "forbidden", "state lock", "out of memory", "too many requests",
                               "invalid", "not found", "error refreshing", "failed to load", "permission denied",
                               "provider produced", "backend configuration", "no changes", "invalid variable",
                               "unable to access", "provider configuration", "not allowed", "interrupted")
                    for step, line in re.findall(r"fixture-trace (validate|plan|apply) ([0-9]{1,4})", tail):
                        print("runner stage", step, line)
                    print("exit", pod_name, cs["name"], stopped["exitCode"], stopped.get("reason"),
                          [x for x in markers if x in tail])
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
    if (not __debug__ or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or os.environ.get("GITHUB_ACTIONS") != "true" or not l.LAB.startswith("iacstack-rfc005-007-p")
            or D.resolve() != Path(os.environ["RUNNER_TEMP"]).resolve() / l.LAB
            or (D / "created").read_text().strip() != l.LAB
            or os.environ.get("KUBECONFIG") != str(D / "kubeconfig")
            or k("config", "current-context").stdout.strip() != "kind-" + l.LAB):
        raise SystemExit("Expected an owned, disposable hosted Kind lab with assertions enabled")
    print("subject", os.environ["CANDIDATE"], b.DRIVER, l.ENGINE, l.REF, l.RUNNER)
    if ARGO:
        b.setup()
    cfg = json.loads(command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout)
    if os.environ["PROFILE"] == "bounds":
        import delivery
        import windows
        assert test_case(features, cfg)
        success = test_case(delivery.exercise, b.native(), downstream, replace_leader)
        success &= test_case(windows.exercise, cfg, b.native(), downstream)
        if not success:
            raise SystemExit(1)
        return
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

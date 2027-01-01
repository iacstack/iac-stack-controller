"""One real, local, two-child Composition. No status or workflow patches."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path("tests/e2e/variants").resolve()))
import live as v
import parents
from rfc_kind import NS, cli, command, k, pending, run, status, wait

l, c = v.l, v.composition
PARENT = "status-pair"


def configure(package, entry, row):
    if entry["name"] == "pair":
        entry["workflows"].append("review-terraform")
        spec = package["stacks"][-1]["spec"]
        spec.update(workflowRef=dict(name="review-terraform"),
                    reconciliation=dict(driftCheckInterval="60s"))


def check_view(name, expected):
    api = status(name)["summary"]
    doc = json.loads(cli("status", name, "-o", "json"))
    assert doc["summary"] == api and all(api[key] == value for key, value in expected.items())
    lines = cli("status", name).splitlines()
    assert " ".join(lines[0].split()) == "NAME STATUS APPROVAL DRIFT NEXT ACTION AGE"
    cells = (name, api["status"], api["approval"], api["drift"], api["nextAction"])
    assert " ".join(lines[1].split()[:-1]) == " ".join(
        {"InSync": "In sync", "None": "—", "NotApplicable": "—"}.get(x, x) for x in cells)
    detail = cli("describe", name)
    assert all(k in detail for k in ("Human decision", "Decision delivery", "Write authorization"))
    print("PASS API and plugin", lines[1])


def during_repair(name, gate):
    wait(lambda: (s := status(name)).get("claim", {}).get("workflowUID") == gate["workflowUID"]
         and s.get("summary", {}).get("phase") == "Applying", 120)
    st = parents.actor(PARENT, "DriftDetected", "Operator", "app")
    assert st["counts"]["DriftDetected"] == 1 and st["counts"]["Ready"] == 1
    assert json.loads(cli("composition", "describe", PARENT, "-o", "json"))["phase"] == "DriftDetected"
    check_view(name, dict(drift="Detected", driftCondition="DriftDetected", approval="Approved",
                          delivery="Confirmed", authorization="Claimed"))
    assert l.data(name) == "external"
    metrics(name, "Detected")


def approve(name, gate, repair=False):
    check_view(name, dict(approval="Pending", review="Current", status="Awaiting approval"))
    plan = cli("plan", name).encode()
    assert sha256(plan).hexdigest() == gate["approval"]["preview"]["sha256"]
    # Capture only safe fields. A polling loop can miss the durable Accepted write.
    fields = ["workflowUID", "approval", "delivery", "authorization"]
    template = '{"|"}'.join("{.status.summary." + f + "}" for f in fields) + '{"\\n"}'
    trace = l.D / ("events-" + str(gate["sequence"]))
    with trace.open("w") as out:
        proc = subprocess.Popen(["kubectl", "-n", NS, "get", "iacstack", name, "--watch",
                                 "-o", "jsonpath=" + template], stdout=out)
        try:
            def rows():
                return [line.split("|")[1:] for line in trace.read_text().splitlines()
                        if line.startswith(gate["workflowUID"] + "|") and line.count("|") == 3]

            wait(lambda: any(a == "Pending" for a, _, _ in rows()), 30)
            if repair:
                # Existing parity barrier in the disposable image, immediately
                # after claim and before the actual Terraform provider write.
                l.control(name, "claimed")
            try:
                cli("approve", name, "--plan-id", gate["approval"]["planID"])
                if repair:
                    during_repair(name, gate)
            finally:
                if repair:
                    l.control(name, "run")
            finished = l.done(name, after=gate["sequence"] - 1)
            assert finished["workflowUID"] == gate["workflowUID"] and l.data(name) == "initial"
            events = rows()
            recorded = next(i for i, (a, d, t) in enumerate(events)
                            if a == "Approved" and d == "Pending" and t != "Claimed")
            claimed = next(i for i, (_, _, t) in enumerate(events) if t == "Claimed")
            assert recorded < claimed
            assert any(a == "Approved" and d == "Confirmed" for a, d, _ in events[recorded:claimed + 1])
            print("PASS reviewed digest, decision, delivery and claim", gate["sequence"])
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    check_view(name, dict(status="Ready", drift="InSync", effect="Verified"))


def metrics(name, state):
    def seen():
        path = f"/api/v1/namespaces/{NS}/pods/{v.leader()}:8080/proxy/metrics"
        lines = k("get", "--raw", path).stdout.splitlines()
        counter = 'iacstack_composition_status_writes_total{phase="DriftDetected",reason="DriftDetected"} '
        return any(line.startswith(counter) and float(line.split()[-1]) >= 1 for line in lines) and any(
            line.startswith("iacstack_drift_observation_state{") and f'stack="{name}"' in line
            and f'state="{state}"' in line and line.endswith(" 1") for line in lines)
    wait(seen, 35)
    print("PASS metrics", state)


def verify_versions(parent, app, sibling):
    group = json.loads(k("get", "--raw", "/apis/iacstack.io").stdout)
    assert group["preferredVersion"]["version"] == "v1beta1"
    paths = list(Path("config/crd").glob("*.yaml")) + [Path("config/optional/iacstackcomposition.yaml")]
    assert len(paths) == 8
    for path in paths:
        crd = json.loads(k("get", "-f", str(path), "-o", "json").stdout)
        assert crd["status"]["storedVersions"] == ["v1beta1"]
        assert {v["name"]: v["storage"] for v in crd["spec"]["versions"] if v["served"]} == {
            "v1alpha1": False, "v1beta1": True}
    for resource, name in [("iacstackcompositions", parent), ("iacstacks", app), ("iacstacks", sibling)]:
        def consistent():
            views = []
            for version in ("v1alpha1", "v1beta1"):
                path = f"/apis/iacstack.io/{version}/namespaces/{NS}/{resource}/{name}"
                item = json.loads(k("get", "--raw", path).stdout)
                assert item["apiVersion"] == "iacstack.io/" + version
                meta = item["metadata"]
                views.append((meta["resourceVersion"], meta["uid"], meta["generation"], item["spec"], item["status"]))
            if views[0][0] != views[1][0]:
                return False
            assert views[0] == views[1]
            return True
        wait(consistent, 30)
    print("PASS beta storage x8 and cross-version UID, generation, spec and status")


def main():
    owned = l.LAB.startswith("iacstack-rfc005-007-s091-")
    if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted":
        owned = owned or (l.LAB.startswith("iacstack-rfc005-007-p" + os.environ["GITHUB_RUN_ID"] + "-")
                          and os.environ["CANDIDATE"] == os.environ["GITHUB_SHA"])
    if (not __debug__ or not owned
            or l.D.name != l.LAB or Path.cwd() != l.D / "tree"
            or (l.D / "created").read_text().strip() != l.LAB
            or os.environ["KUBECONFIG"] != str(l.D / "kubeconfig")
            or k("config", "current-context").stdout.strip() != "kind-" + l.LAB):
        raise SystemExit("Expected an owned disposable local Kind with assertions enabled")
    v.b.setup()
    cfg = json.loads(command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout)
    parents.configure(cfg, configure)
    with v.b.review_access():
        c.create(c.generate(PARENT, "pair"))
        st = parents.actor(PARENT, "WaitingForApproval", "Reviewer", "app")
        names = {x["id"]: x["name"] for x in st["children"]}
        n, net = names["app"], names["net"]
        original = (v.uid(n), v.uid(net), run(net)["sequence"])
        gate = pending(n)
        approve(n, gate)
        assert parents.actor(PARENT, "Ready", "Controller")["counts"]["Ready"] == 2
        l.drift(n)
        repair = pending(n, gate["workflowUID"])
        assert repair["trigger"] == "DriftCheck" and repair["approval"]["planID"] != gate["approval"]["planID"]
        parents.actor(PARENT, "WaitingForApproval", "Reviewer", "app")
        check_view(n, dict(drift="Detected", driftCondition="DriftDetected", approval="Pending"))
        approve(n, repair, repair=True)
        st = parents.actor(PARENT, "Ready", "Controller")
        assert st["counts"]["Ready"] == 2 and not st["counts"].get("DriftDetected")
        assert json.loads(cli("composition", "describe", PARENT, "-o", "json"))["phase"] == "Ready"
        metrics(n, "InSync")
        verify_versions(PARENT, n, net)
        assert original == (v.uid(n), v.uid(net), run(net)["sequence"])
        print("PASS real drift and recovery", os.environ["CANDIDATE"])


if __name__ == "__main__":
    main()

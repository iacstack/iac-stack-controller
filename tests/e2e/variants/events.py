"""Trace persisted reservations and force both sides of CheckRequest creation."""
import json
import subprocess
import threading
import time

import live as v
import lab as l
from rfc_kind import NS, EXEC, apply, get, k, patch, status, wait

CHECKS = "iacstackcheckrequests"
POLICY = "lab-check-delivery"
ADMISSION = "admissionregistration.k8s.io/v1"


def gate(cut, target):
    after = cut == "after"
    rule = dict(apiGroups=["iacstack.io"], apiVersions=["*"],
                operations=["UPDATE" if after else "CREATE"], resources=[CHECKS + ("/status" if after else "")])
    condition = f"request.namespace == '{NS}' && object.spec.stackRef.name == '{target}'"
    apply(dict(apiVersion=ADMISSION, kind="ValidatingAdmissionPolicy", metadata=dict(name=POLICY),
               spec=dict(failurePolicy="Fail", matchConstraints=dict(resourceRules=[rule]),
                         matchConditions=[dict(name="one-target", expression=condition)],
                         validations=[dict(expression="false", message="lab delivery interruption")])),
          dict(apiVersion=ADMISSION, kind="ValidatingAdmissionPolicyBinding", metadata=dict(name=POLICY),
               spec=dict(policyName=POLICY, validationActions=["Deny"])))
    time.sleep(3)


def ungate():
    for kind in ("validatingadmissionpolicybinding", "validatingadmissionpolicy"):
        k("delete", kind, POLICY)


def watch(source, rv, rows):
    url = f"/apis/iacstack.io/v1alpha1/namespaces/{NS}/iacstacks?watch=true&timeoutSeconds=600"
    url += f"&fieldSelector=metadata.name%3D{source}&resourceVersion={rv}"
    proc = subprocess.Popen(["kubectl", "get", "--raw", url], stdout=subprocess.PIPE)

    def consume():
        for line in proc.stdout:
            obj = json.loads(line)["object"]
            event = obj.get("status", {}).get("outputContractV2", {})
            record = (event.get("eventDigest"), event.get("delivery", {}), event.get("after"),
                      event.get("dispatchReason"), bool(event.get("dispatchPending")))
            if not rows or rows[-1] != record:
                rows.append(record)
                d = record[1]
                print("cursor", obj["metadata"]["resourceVersion"], record[0], d.get("target"), d.get("uid"),
                      d.get("generation"), d.get("name"), "started" if d.get("started") else
                      "reserved" if d else "advanced", *record[2:])

    threading.Thread(target=consume, daemon=True).start()
    return proc


def trace(cfg, source, targets, keys, first, change, downstream=None):
    downstream = downstream or v.downstream
    v.features(cfg)
    l.new(source, value=first, outputs=keys)
    l.done(source)
    for i in range(0, 9, 2):
        for n in targets[i:i + 2]:
            l.new(n, dependsOn=[dict(name=source, checkOnOutputChange=True, checkOutputKeys=["db", "db_list"])])
        for n in targets[i:i + 2]:
            l.done(n)
    before = downstream(targets)
    ids = {n: (m["uid"], m["generation"]) for n in targets for m in [get("iacstack", n)["metadata"]]}
    seen = set()
    for sequence, (cut, value) in enumerate([("normal", change), ("after", "third:alpha:4"),
                                              ("before", "fourth:alpha:5")], 1):
        # Keep the replacement from interrupting a second target or native submission.
        focus = targets[-1]
        rows = []
        proc = watch(source, get("iacstack", source)["metadata"]["resourceVersion"], rows)
        if cut != "normal":
            gate(cut, focus)
        try:
            patch(source, inputs=dict(message=value))
            final = l.done(source, sequence)

            def event():
                observed = status(source)
                assert "executionHistory" not in observed
                e = observed.get("outputContractV2", {})
                assert len(json.dumps(e, separators=(",", ":")).encode()) <= 16384
                return e if e.get("workflowUID") == final["workflowUID"] else {}

            digest = wait(lambda: event().get("eventDigest"))

            def requests():
                return [q for q in get(CHECKS)["items"] if q["spec"].get("upstream", {}).get("sha256") == digest]

            def snapshot(label):
                e = event()
                d = e.get("delivery", {})
                batch = requests()
                print("snapshot", cut, label, v.leader(), digest, e.get("dispatchReason"), e.get("after"),
                      d.get("target"), d.get("uid"), d.get("generation"), d.get("started"), len(batch))
                for q in batch:
                    t = q["spec"]["stackRef"]
                    print("readback", label, t["name"], t["uid"], ids[t["name"]][1], q["metadata"]["uid"],
                          q.get("status", {}).get("deliveryUID"))
                return batch

            if cut == "after":
                wait(lambda: any(q["spec"]["stackRef"]["name"] == focus for q in requests()))
                initial = snapshot("before-change")
                held = next(q for q in initial if q["spec"]["stackRef"]["name"] == focus)
                assert not held.get("status", {}).get("deliveryUID")
                assert event()["delivery"]["started"]
            elif cut == "before":
                wait(lambda: event().get("dispatchReason") == "DeliveryUnknown")
                initial = snapshot("before-change")
            else:
                initial = snapshot("stable-leader")
            if cut != "normal":
                def isolated():
                    others = [q for q in requests() if q["spec"]["stackRef"]["name"] != focus]
                    return len(others) == 8 and all(q.get("status", {}).get("phase") == "Succeeded" for q in others)
                wait(isolated, 240)
                snapshot("isolated")
                v.replace_leader()
                snapshot("after-change")
        finally:
            if cut != "normal":
                ungate()
        try:
            completed = wait(lambda: (e := event()) and not e.get("dispatchPending") and e)
            batch = snapshot("closed")
            expected = set(targets)
            if cut == "before":
                assert completed.get("dispatchReason") == "DeliveryUnknown"
                expected.remove(focus)
            else:
                assert not completed.get("dispatchReason")
            assert len(batch) == len(expected) and {x["spec"]["stackRef"]["name"] for x in batch} == expected
            assert {x["metadata"]["uid"] for x in initial} <= {x["metadata"]["uid"] for x in batch}
            wait(lambda: any(row[0] == digest and not row[4] for row in rows), 15)
            for n in targets:
                ds = [d for ev, d, *_ in rows if ev == digest and d.get("target") == n]
                assert ds and not ds[0].get("started") and ds[-1].get("started")
                assert {(d["uid"], d["generation"]) for d in ds} == {ids[n]}
                assert len({d["name"] for d in ds}) == 1
            if cut == "before":
                assert any(ev == digest and after == focus and reason == "DeliveryUnknown"
                           for ev, d, after, reason, pending in rows)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        batch = wait(lambda: (items := requests()) and all(q.get("status", {}).get("phase") in
                     ("Succeeded", "Rejected", "Blocked", "Failed") for q in items) and items, 300)
        for q in batch:
            print("outcome", cut, digest, q["spec"]["stackRef"]["name"], q["metadata"]["uid"],
                  q["status"].get("workflowUID"), q["status"].get("reason"))
        assert len(batch) == len(expected) == len({x["status"]["workflowUID"] for x in batch})
        for q in batch:
            t, up, st = q["spec"]["stackRef"], q["spec"]["upstream"], q["status"]
            assert t["uid"] == ids[t["name"]][0] and up["workflowUID"] == final["workflowUID"]
            assert up["version"] == "v2" and up["name"] == source
            assert st["deliveryUID"] == q["metadata"]["uid"] and st["reason"] == "ChangesDetected"
            assert get(v.b.native(), st["workflow"], EXEC)["metadata"]["uid"] == st["workflowUID"]
            assert st["workflowUID"] not in seen
            seen.add(st["workflowUID"])
            print("verified", cut, digest, t["name"], t["uid"], ids[t["name"]][1],
                  q["metadata"]["uid"], st["workflowUID"])
        assert downstream(targets) == before and len(requests()) == len(expected)
        print("PASS", cut, len(batch), "of 9", completed.get("dispatchReason", "confirmed"), digest)


def exercise(cfg):
    trace(cfg, "compose-source", ["compose-db-" + s for s in "abcdefghi"],
          ["db", "db_list", "compute"], "one:alpha:1", "two:alpha:3")

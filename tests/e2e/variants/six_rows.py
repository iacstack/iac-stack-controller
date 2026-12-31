"""Exercise the six-gate catalog with missing and stale child observations."""
import time

import composition as c
import events
import lab as l
import live as v
import parents
from rfc_kind import NS, apply, cli, get, k, pending, run, wait


NAME = "six-gates"


def cross(uid, members, phase, stale=None):
    """Read the children between two reads of a single parent snapshot."""
    def read():
        parent = get(c.PARENT, NAME)
        st, meta = parent["status"], parent["metadata"]
        assert meta["uid"] == uid
        if st.get("phase") != phase or meta["generation"] != st.get("observedGeneration"):
            return
        rows = st["children"]
        assert len(rows) == 6 and {r["name"]: r["uid"] for r in rows} == members
        observed = []
        for row in rows:
            child = get("iacstack", row["name"])
            m, s = child["metadata"], child.get("status", {})
            assert m["uid"] == row["uid"]
            generation, seen = m["generation"], s.get("observedGeneration")
            if (row.get("generation"), row.get("observedGeneration")) != (generation, seen):
                return
            if row["name"] == stale:
                if seen == generation or seen is None or row["reason"] != "Stale":
                    return
            elif seen != generation:
                return
            if phase == "Ready":
                assert row["phase"] == "Ready" and any(cond["type"] == "Ready" and cond["status"] == "True"
                                                      for cond in s["conditions"])
            observed.append((row["id"], m["uid"], generation, seen, row["phase"], row["reason"]))
        after = get(c.PARENT, NAME)["metadata"]
        if meta["resourceVersion"] != after["resourceVersion"]:
            return
        assert meta["generation"] == after["generation"] and after["uid"] == uid
        ready, = [c for c in st["conditions"] if c["type"] == "Ready"]
        assert (ready["status"] == "True") == (phase == "Ready")
        if phase == "Ready":
            assert st["counts"]["Ready"] == 6
        print("PASS six rows", phase, uid, meta["generation"], st["observedGeneration"], after["generation"],
              meta["resourceVersion"], observed)
        return st
    return wait(read, 180)


def hold_observation(child):
    resource = dict(apiGroups=["iacstack.io"], apiVersions=["*"], operations=["UPDATE"],
                    resources=["iacstacks/status"])
    apply(dict(apiVersion=events.ADMISSION, kind="ValidatingAdmissionPolicy", metadata=dict(name=events.POLICY),
               spec=dict(failurePolicy="Fail", matchConstraints=dict(resourceRules=[resource]),
                         matchConditions=[dict(name="one-row", expression=
                                               f"request.namespace == '{NS}' && request.name == '{child}'")],
                         validations=[dict(expression="false", message="lab holds one child observation")])),
          dict(apiVersion=events.ADMISSION, kind="ValidatingAdmissionPolicyBinding", metadata=dict(name=events.POLICY),
               spec=dict(policyName=events.POLICY, validationActions=["Deny"])))
    time.sleep(4)


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, parents.package_options)
    doc = c.generate(NAME, "bundle")
    doc["spec"]["suspend"] = True
    key = "count/iacstacks.iacstack.io"
    assert not get("iacstack")["items"]
    apply(l.obj("ResourceQuota", "missing-child", NS, "v1", spec=dict(hard={key: "5"})))
    try:
        wait(lambda: get("resourcequota", "missing-child").get("status", {}).get("used", {}).get(key) == "0")
        c.create(doc)
        uid = get(c.PARENT, NAME)["metadata"]["uid"]
        partial = wait(lambda: (m := c.members(uid)) and len(m) == 5 and m)
        wait(lambda: get("resourcequota", "missing-child")["status"]["used"][key] == "5")
        st = c.state(NAME)
        assert len(st["children"]) == 6 and st["phase"] != "Ready"
        assert not any(r["type"] == "Ready" and r["status"] == "True" for r in st["conditions"])
        assert all(get("iacstack", n)["spec"]["suspend"] and not run(n) for n in partial)
        print("PASS absent child", uid, st["phase"], st["reason"], sorted(partial.values()))
    finally:
        k("-n", NS, "delete", "resourcequota", "missing-child")
    st = c.phase(NAME, "Suspended")
    members = c.members(uid)
    assert len(members) == len(set(members.values())) == 6 and partial.items() <= members.items()
    job = next(r["name"] for r in st["children"] if r["id"] == "jobs")
    wait(lambda: (obj := get("iacstack", job)).get("status", {}).get("observedGeneration") ==
         obj["metadata"]["generation"])
    hold_observation(job)
    try:
        c.change(NAME, dict(suspend=False))
        cross(uid, members, "Partial", job)
    finally:
        events.ungate()
    with v.b.review_access():
        gate = pending(job)
        assert cross(uid, members, "WaitingForApproval")["template"]["commit"] == commit
        assert not l.data(job)
        cli("approve", job, "--plan-id", gate["approval"]["planID"])
        first = l.done(job)
        assert first["workflowUID"] == gate["workflowUID"]
        cross(uid, members, "Ready")
        assert all(l.data(n) == "initial" for n in members)
        l.drift(job)
        drift = pending(job, first["workflowUID"])
        assert drift["trigger"] == "DriftCheck"
        cross(uid, members, "WaitingForApproval")
        cli("reject", job, "--plan-id", drift["approval"]["planID"])
        denied = l.done(job, first["sequence"], None)
        assert denied["acceptedApproval"]["decision"] == "Reject" and denied["result"] == "ReconcileBlocked"
        cross(uid, members, "Blocked")
        assert l.data(job) == "external"
        c.change(NAME, dict(parameters=dict(message="corrected")))
        gate = pending(job, drift["workflowUID"])
        cli("approve", job, "--plan-id", drift["approval"]["planID"], reject=True)
        assert c.state(NAME)["phase"] != "Ready"
        cli("approve", job, "--plan-id", gate["approval"]["planID"])
        cross(uid, members, "Ready")
        assert c.members(uid) == members and all(l.data(n) == "corrected" for n in members)
        print("PASS same six recovered", uid, sorted(members.values()))

"""An independent HTTP reader and a server-side break between child CREATE and readback."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
import json
import re
import select
import subprocess
import time

import client as transport
import composition as c
import events
import lab as l
import live as v
import parents
from rfc_kind import NS, apply, get, k, run, wait


@contextmanager
def session(actor, log):
    proc = subprocess.Popen(["kubectl", "--as", actor, "proxy", "--port=0", "--address=127.0.0.1"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        assert select.select([proc.stdout], [], [], 20)[0]
        port = int(re.search(r"127\.0\.0\.1:(\d+)", proc.stdout.readline())[1])

        def exchange(verb, path, expected, data=None, lose=False):
            conn = HTTPConnection("127.0.0.1", port, timeout=30)
            try:
                conn.request(verb, path, json.dumps(data) if data else None, {"Content-Type": "application/json"})
                response = conn.getresponse()
                log.append((actor, verb, path, response.status))
                print("HTTP", actor, verb, path, response.status, "discard body" if lose else "read")
                assert response.status == expected
                if not lose:
                    return json.loads(response.read())
            finally:
                conn.close()
        yield exchange
    finally:
        proc.terminate()
        proc.wait(timeout=20)


def admission():
    api = events.ADMISSION
    key = events.POLICY
    rule = dict(apiGroups=["iacstack.io"], apiVersions=["v1alpha1", "v1beta1"], operations=["UPDATE"],
                resources=["iacstackcompositions/status"])
    apply(dict(apiVersion=api, kind="ValidatingAdmissionPolicy", metadata=dict(name=key),
               spec=dict(failurePolicy="Fail", matchConstraints=dict(resourceRules=[rule]),
                         validations=[dict(expression=f"request.namespace != '{NS}' || request.name != 'cut' || "
                                          "object.status.reason != 'Readback'", message="lab readback held")])),
          dict(apiVersion=api, kind="ValidatingAdmissionPolicyBinding", metadata=dict(name=key),
               spec=dict(policyName=key, validationActions=["Deny"])))
    time.sleep(4)


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, lambda *args: None)
    config = f"/api/v1/namespaces/{NS}/configmaps/"
    transport.permission(c.WRITER, "capabilities-reader", [
        dict(apiGroups=[""], resources=["configmaps"], verbs=["get"],
             resourceNames=[c.AUDIENCE, "iacstack-capabilities"])])
    log = []
    api = transport.API
    with session(c.WRITER, log) as call:
        caps = json.loads(call("GET", config + "iacstack-capabilities", 200)["data"]["capabilities.json"])
        catalog = json.loads(call("GET", config + c.AUDIENCE, 200)["data"]["catalog.json"])
        rev = catalog["configRevision"]
        now = datetime.now(timezone.utc)
        assert caps["schema"] == "iacstack.io/capabilities/v1"
        print("discovery", {field: caps.get(field) for field in
              ("schema", "controllerVersion", "composition", "catalog", "history", "outputContracts", "readyUntil")},
              "revision matches", caps["configRevision"] == rev)
        for expired, sample in [(now + timedelta(minutes=4), caps), (now, dict(caps, composition="disabled")),
                                (now, dict(caps, outputContracts="disabled"))]:
            if transport.allowed(sample, rev, expired):
                raise AssertionError("submission should be disabled")
        assert not any(row[1] == "POST" for row in log)
        assert transport.allowed(caps, rev, now)
        print("PASS expired, disabled and composition-only refused without POST")
        item = next(it for it in catalog["entries"] if it["name"] == "single")
        doc = l.obj("IaCStackComposition", "cut", spec=dict(
            suspend=True, templateRef={k: item[k] for k in ("name", "version", "digest")},
            parameters=dict(message="never-applied")))
        with session("other-team", log) as denied:
            denied("GET", config + c.AUDIENCE, 403)
            denied("POST", api, 403, doc)
        assert not get(c.PARENT)["items"]
        admission()
        try:
            call("POST", api, 201, doc, lose=True)
            parent = call("GET", api + "/cut", 200)
            uid = parent["metadata"]["uid"]
            assert parent["spec"] == doc["spec"]
            assert parent["metadata"]["namespace"] == NS and parent["metadata"]["name"] == "cut"
            print("PASS discarded response exact readback", uid, parent["metadata"]["resourceVersion"])
            initial = wait(lambda: c.members(uid))
            assert len(initial) == 1
            child = next(iter(initial))
            assert get("iacstack", child)["spec"]["suspend"] and not run(child)
            assert c.state("cut")["reason"] == "Reserved"
            v.replace_leader()
            assert c.members(uid) == initial and c.state("cut")["reason"] == "Reserved"
            assert get("iacstack", child)["spec"]["suspend"] and not run(child) and not l.data(child)
            assert get(c.PARENT, "cut")["metadata"]["uid"] == uid
            print("PASS staged across restart", uid, initial[child])
        finally:
            events.ungate()
        st = c.phase("cut", "Suspended")
        assert st["children"][0]["uid"] == initial[child] and st["template"]["commit"] == commit
        assert c.members(uid) == initial and not run(child)
        # Independent conflict probe. The client reads once after 409 and never switches endpoints.
        call("POST", api, 409, doc)
        assert call("GET", api + "/cut", 200)["metadata"]["uid"] == uid
        c.as_user("operator", "delete", c.PARENT, "cut", "--wait=false")
        wait(lambda: not k("-n", NS, "get", c.PARENT, "cut", "--ignore-not-found", "-o", "name").stdout)
        c.create(doc)
        other = call("GET", api + "/cut", 200)["metadata"]["uid"]
        assert other != uid
        assert [record[3] for record in log if record[1] == "POST"] == [403, 201, 409]
        assert all(record[2] == api for record in log if record[1] == "POST")
        assert v.uid(child) == initial[child] and not run(child) and not l.data(child)
        assert get("iacstack", child)["spec"]["suspend"]
        print("PASS single endpoint, no retry on UID change", uid, other)

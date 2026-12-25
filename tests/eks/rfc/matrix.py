"""Live lab only. Reuse the S3-backed baseline, real Argo and its isolated session."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
import yaml

from run import body, command, progress, require, wait

OLD = "441065d5efef9e6b9236f6c97954dec6258b4d0a"
RELEASE = dict(repository="ghcr.io/iacstack/iacstack-controller",
               digest="sha256:aa233d5644b4127e0ab9e7256a67f01981cb21dcbf05fcb8734086350be1f84e")


def digest_transport(templates):
    """Hand the published Argo artifact to the trusted gate publisher."""
    def step(name):
        found, = [s for t in templates.values() for g in t.get("steps", ()) for s in g if s["name"] == name]
        return found
    step("review")["arguments"]["artifacts"] = [
        {"name": "preview", "from": "{{steps.plan.outputs.artifacts.plan-review-text}}"}]
    templates["review"]["inputs"]["artifacts"] = [{"name": "preview"}]
    step("approval-request")["arguments"]["artifacts"] = [
        {"name": "preview", "from": "{{inputs.artifacts.preview}}"}]
    publisher = templates["approval-request"]
    publisher["inputs"]["artifacts"] = [{"name": "preview", "path": "/tmp/published.txt", "archive": {"none": {}}}]
    publisher["container"]["env"].extend([
        {"name": "IACSTACK_REVIEW_FILE", "value": "/tmp/published.txt"},
        {"name": "IACSTACK_WORKFLOW_UID", "value": "{{workflow.uid}}"}])


def validate_image(lab):
    image = os.environ["EKS_COMPANION_IMAGE"]
    require(re.fullmatch(re.escape(f"{lab.account}.dkr.ecr.{lab.region}.amazonaws.com/iacstack-e2e") +
                         r"@sha256:[a-f0-9]{64}", image), "Companion must be in private lab ECR")
    return image


def install(lab, values, source):
    path = lab.output / "suite-values.yaml"
    path.write_text(yaml.safe_dump(values))
    lab.release = True
    command("helm", "upgrade", "--install", "iacstack-controller", str(source / "charts/iacstack-controller"),
            "-n", lab.ns, "-f", str(path), "--wait", "--timeout", "5m", timeout=340)
    lab.k("rollout", "status", "deployment/iacstack-controller", "--timeout=180s", timeout=200)


def crds():
    return {r["metadata"]["name"]: r["metadata"]["uid"] for r in
            json.loads(command("kubectl", "get", "crd", "-o", "json").stdout)["items"]
            if r["spec"]["group"] == "iacstack.io"}


def evidence(lab, case, **data):
    path = lab.output / "rfc.json"
    records = json.loads(path.read_text()) if path.exists() else {}
    records[case] = dict(candidate=os.environ["EKS_CANDIDATE_SHA"], harness=lab.sha, **data)
    path.write_text(json.dumps(records, indent=2))


class Matrix:
    def __init__(self, lab, values):
        self.lab = lab
        self.source = Path(os.environ["EKS_CANDIDATE_DIR"])
        self.values = deepcopy(values)
        self.values["controller"]["watchAllNamespaces"] = False
        if lab.suite == "tekton-native":
            # Preserve all pinned native aliases when installing the test calendar.
            return
        self.values["workflows"] = [a for a in self.values["workflows"]
                                    if a["name"] in {"compose-direct", "compose-manual"}]
        self.direct, self.manual = self.values["workflows"]

    def cli(self, *args, ok=True):
        env = os.environ | {"PATH": os.environ["EKS_TERMINAL_BIN"] + ":" + os.environ["PATH"]}
        result = command("kubectl", "iacstack", *args, "-n", self.lab.ns, "-o", "json", env=env, check=ok)
        if not ok:
            require(result.returncode != 0, "unexpected CLI acceptance")
            return result.stderr
        return json.loads(result.stdout)

    def setup(self):
        lab = self.lab
        if lab.suite != "rfc":
            self.configure()
            install(lab, self.values, self.source)

    def configure(self):
        lab = self.lab
        if lab.suite in ("impact", "rfc"):
            lab.k("create", "serviceaccount", "check-executor")
            lab.bind("check-executor", ["check-executor"], [
                dict(apiGroups=["argoproj.io"], resources=["workflowtaskresults"], verbs=["create", "patch"])])
            sa = body("ServiceAccount", "checker", lab.ns, automountServiceAccountToken=False)
            secret = body("Secret", "check-executor.service-account-token", lab.ns,
                          type="kubernetes.io/service-account-token")
            secret["metadata"]["annotations"] = {"kubernetes.io/service-account.name": "check-executor"}
            lab.apply(sa, secret)
            self.direct["check"] = dict(image=validate_image(lab), serviceAccountName="checker",
                serviceAccountUID=lab.get("sa", "checker")["metadata"]["uid"], executorServiceAccountName="check-executor")
        if lab.suite in ("window", "rfc"):
            lab.bind("managed-claim", [lab.sa], [
                dict(apiGroups=["iacstack.io"], resources=["iacstackclaims"], verbs=["create"])])
            self.manual["contract"] = dict(self.manual["contract"], controllerClaim=True)

    def run(self, case):
        return getattr(self, case)()

    def close(self):
        pass

    def upgrade(self):
        lab = self.lab
        old = Path("released-source")
        require(command("git", "-C", str(old), "rev-parse", "HEAD").stdout.strip() == OLD and not crds(),
                "Bootstrap must be first in a new lab")
        legacy = deepcopy(self.values)
        legacy["image"] = RELEASE
        legacy["workflows"] = [legacy["workflows"][0]]
        install(lab, legacy, old)
        before = crds()
        require(len(before) == 4, "Expected four release CRDs")
        name = "compose-upgrade"
        lab.new(name, "direct", "legacy")
        first = lab.done(name)
        lab.assert_cm(name, "legacy")
        target = lab.cm(name)["metadata"]["uid"]
        state = lab.state(name)
        uid = lab.workflow(first)["metadata"]["uid"]
        stack_uid = lab.get("iacstack", name)["metadata"]["uid"]
        require(first["reason"] == "Verified" and first["workflowUID"] == uid, "Unverified baseline")
        self.configure()
        command("kubectl", "apply", "-f", str(self.source / "config/crd"))
        after = crds()
        require(len(after) == 7 and before.items() <= after.items(), "CRD replacement or missing extension")
        for revision in ("candidate", "rollback", "restored"):
            if revision == "rollback":
                # Only the legacy direct stack exists. Keep all seven CRDs installed.
                command("helm", "rollback", "iacstack-controller", "1", "-n", lab.ns, "--wait",
                        "--timeout", "4m", timeout=260)
            else:
                install(lab, self.values, self.source)
            expected = RELEASE if revision == "rollback" else self.values["image"]
            deployment = lab.get("deployment", "iacstack-controller")
            require(deployment["spec"]["template"]["spec"]["containers"][0]["image"] ==
                    expected["repository"] + "@" + expected["digest"], "Unexpected manager image")
            time.sleep(16)
            current = lab.active(name)
            require(current["workflowUID"] == uid and current["sequence"] == first["sequence"] and
                    lab.cm(name)["metadata"]["uid"] == target and lab.state(name) == state and crds() == after and
                    lab.get("iacstack", name)["metadata"]["uid"] == stack_uid, "Replay or replaced identity")
            progress("upgrade=" + revision + " preserved=PASS")
        lab.patch(name, inputs={"message": "upgraded"})
        final = lab.done(name, after=first["sequence"])
        lab.assert_cm(name, "upgraded")
        require(final["reason"] == "Verified" and lab.cm(name)["metadata"]["uid"] == target and
                final["closure"] == "Confirmed" and lab.state(name) != state, "No verified post-upgrade change")
        lab.no_lock(name)
        evidence(lab, "upgrade", crds=[4, 7], original=uid, stack=stack_uid, current=final["workflowUID"])

    def impact(self):
        lab = self.lab
        parent, child = "compose-producer", "compose-consumer"
        lab.new(parent, "direct", "contract-v1")
        initial = lab.done(parent)
        lab.new(child, "direct", "contract-v1", depends=parent)
        original = lab.done(child)
        lab.assert_cm(child, "contract-v1")
        state = lab.state(child)
        target = lab.cm(child)["metadata"]["resourceVersion"]
        topology = self.cli("impact", parent)
        require([(x["name"], x["depth"]) for x in topology["descendants"]] == [(child, 1)], "Unexpected impact")
        def events():
            return json.loads(lab.k("get", "iacstackcheckrequests", "-o", "json").stdout)["items"]
        require(not events(), "Baseline counted as change")
        lab.patch(parent, inputs={"message": "contract-v2"})
        latest = lab.done(parent, after=initial["sequence"])
        lab.assert_cm(parent, "contract-v2")
        check = wait(lambda: next((q for q in events() if q.get("status", {}).get("phase") in
                                  ("Succeeded", "Failed", "Rejected", "Blocked")), None), "Check missing", 240)
        spec, status = check["spec"], check["status"]
        require(status["phase"] == "Succeeded" and status["reason"] == "ChangesDetected" and
                spec["upstream"]["sha256"] == hashlib.sha256(b"contract-v2").hexdigest() and
                spec["upstream"]["workflowUID"] == latest["workflowUID"] and
                spec["stackRef"]["uid"] == lab.get("iacstack", child)["metadata"]["uid"], "Unbound impact")
        if lab.suite == "tekton-native":
            lab.extension.read_only(status)
        else:
            wf = lab.get("workflow", status["workflow"])
            pod = lab.get("pod", status["workflow"])
            main, = [c for c in pod["spec"]["containers"] if c["name"] == "main"]
            require(wf["spec"]["automountServiceAccountToken"] is False and len(wf["spec"]["templates"]) == 1
                    and not any(m["name"] == "exec-sa-token" for m in main.get("volumeMounts", [])), "Unsafe check")
        for resource in ("iacstackclaims", "iacstackrunrequests", "iacstackapprovals"):
            require(lab.k("auth", "can-i", "create", resource, "--as=system:serviceaccount:"+lab.ns+":checker",
                          check=False).stdout.strip() == "no", "Checker can mutate")
        require(self.cli("status", child)["capabilities"]["check"] is True, "Missing check capability")
        self.scrape(child, checks=True)
        stale = deepcopy(spec)
        del stale["upstream"]
        stale["stackRef"]["revisionAnnotation"] = "expired"
        lab.apply(body("IaCStackCheckRequest", "stale", lab.ns, "iacstack.io/v1alpha1", spec=stale))
        wait(lambda: lab.get("iacstackcheckrequest", "stale").get("status", {}).get("reason") == "StaleTarget",
             "Stale pin accepted", 60)
        require(len(events()) == 2 and lab.state(child) == state and lab.active(child)["workflowUID"] == original["workflowUID"]
                and lab.cm(child)["metadata"]["resourceVersion"] == target, "Read path executed a downstream write")
        evidence(lab, "impact", upstream=latest["workflowUID"], check=check["metadata"]["uid"],
                 downstream=original["workflowUID"], result=status["reason"])

    def scrape(self, name, opening=None, checks=False):
        lab = self.lab
        def both():
            pods = json.loads(lab.k("get", "pods", "-l", "app=iacstack-controller", "-o", "json").stdout)["items"]
            if len(pods) != 2:
                return False
            for pod in pods:
                url = f"/api/v1/namespaces/{lab.ns}/pods/{pod['metadata']['name']}:8080/proxy/metrics"
                data = lab.k("get", "--raw", url).stdout.splitlines()
                def value(metric, *labels):
                    rows = [s for s in data if s.startswith("iacstack_"+metric+"{") and all(x in s for x in labels)]
                    return float(rows[0].split()[-1]) if len(rows) == 1 else None
                key = f'stack="{name}"'
                if not ("iacstack_resource_health_available 1" in data and
                        value("execution_engine", key, 'engine="tekton"' if lab.suite == "tekton-native" else 'engine="argo"') == 1 and
                        value("retry_eligible", key) == 0 and
                        value("drift_monitoring_configured", key) == int(bool(opening)) and
                        value("next_remediation_window_timestamp_seconds", key) == opening):
                    return False
                if checks and value("check_requests", 'phase="Succeeded"', f'namespace="{lab.ns}"') != 1:
                    return False
            return True
        wait(both, "HA snapshot disagreement", 55)

    def window(self):
        lab = self.lab
        name = "compose-window" if lab.suite == "tekton-native" else "compose-calendar"
        # A real, closed-then-open calendar. Leave time for first-run image pulls.
        edge = (datetime.now(timezone.utc) + timedelta(minutes=6)).replace(second=0, microsecond=0)
        self.values["driftRemediationWindows"] = [dict(name="lab", kind="allow", namespaces=[lab.ns],
            cron=edge.strftime("%M %H * * *"), duration="12m", timeZone="UTC")]
        install(lab, self.values, self.source)
        lab.new(name, "manual", "governed", drift="60s")
        gate = lab.gate(name)
        lab.submit(name, gate)
        first = lab.done(name)
        lab.assert_cm(name, "governed")
        require(first["reason"] == "Verified" and time.time() < edge.timestamp(), "Initial approval missed closed interval")
        state = lab.state(name)
        lab.k("patch", "cm", name, "--type=merge", "-p", '{"data":{"message":"external"}}')
        def deferred():
            s = lab.get("iacstack", name)["status"]
            x = s["execution"]
            return x.get("nextAllowedWindow") and not s.get("claim") and x
        x = wait(deferred, "Drift was not deferred", 300)
        view = self.cli("status", name)
        require(x["trigger"] == "DriftCheck" and x["drift"] and x["nextAllowedWindow"] ==
                edge.strftime("%Y-%m-%dT%H:%M:%SZ") == view["execution"]["nextAllowedWindow"]
                and view["capabilities"]["claimProtocol"] == "ControllerClaimV1"
                and view["execution"]["retryEligible"] is False and view["execution"]["retryBlockedReason"],
                "CLI and manager disagree on wait")
        self.cli("retry", name, "--execution-uid", x["workflowUID"], ok=False)
        self.scrape(name, opening=edge.timestamp())
        lab.assert_cm(name, "external")
        require(lab.state(name) == state, "State advanced outside window")
        progress("window=DEFERRED_WITHOUT_CLAIM")
        next_gate = wait(lambda: (r := lab.active(name)).get("sequence", 0) > x["sequence"] and
                         r.get("approvalState") == "Pending" and r.get("approval", {}).get("pending") and r,
                         "No new managed approval at opening", 520)
        require(time.time() >= edge.timestamp() and next_gate["workflowUID"] != x["workflowUID"],
                "Premature approval or reused plan")
        if lab.suite == "tekton-native":
            # Argo covers these edits in the existing terminal drift case.
            lab.edit_pending_drift(name, next_gate)
            lab.assert_cm(name, "external")
            require(lab.state(name) == state, "State advanced before drift approval")
        lab.submit(name, next_gate)
        repaired = lab.done(name, after=next_gate["sequence"]-1)
        require(repaired["closure"] == "Confirmed" and repaired["workflowUID"] == next_gate["workflowUID"],
                "Drift approval did not close its original attempt")
        require(repaired["reason"] == "Verified" and lab.state(name) != state and
                lab.get("iacstack", name)["status"]["claim"]["workflow"] == repaired["workflow"], "No verified repair")
        lab.assert_cm(name, "governed")
        lab.no_lock(name)
        evidence(lab, "window", opening=x["nextAllowedWindow"], closed=x["workflowUID"], repaired=repaired["workflowUID"])
        lab.patch(name, suspend=True)

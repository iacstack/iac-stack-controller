"""Optional EKS profile, strictly inside the run's own namespace."""
import hashlib
import json
import os
from pathlib import Path
import yaml

from rfc.matrix import evidence, install, validate_image
from run import command, require, wait, progress

RELEASE = "https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml"
SHA256 = "029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f"


class Experimental:
    def __init__(self, lab, values):
        self.lab = lab
        self.values = values
        self.source = Path(os.environ["EKS_CANDIDATE_DIR"])
        self.examples = self.source / "examples/tekton"
        self.sa = "iacstack-runner"
        self.subject = f"system:serviceaccount:{lab.ns}:{self.sa}"

    def grant(self):
        self.lab.bind("rfc-runner", [self.sa], [
            dict(apiGroups=["iacstack.io"], resources=["iacstacks"], verbs=["get"]),
            dict(apiGroups=["iacstack.io"], resources=["iacstackclaims"], verbs=["create"])])

    def setup(self):
        lab = self.lab
        require(lab.namespace_created and lab.ns.startswith("iacstack-e2e-"), "Not an isolated EKS lab")
        manifest = lab.output / "tekton.yaml"
        command("curl", "--retry", "3", "-fsSL", "--max-time", "75", RELEASE, "-o", str(manifest))
        require(hashlib.sha256(manifest.read_bytes()).hexdigest() == SHA256, "Unexpected Tekton release")
        command("kubectl", "apply", "-f", str(manifest))
        for name in ("tekton-pipelines-controller", "tekton-pipelines-webhook"):
            command("kubectl", "-n", "tekton-pipelines", "rollout", "status", "deployment/"+name,
                    "--timeout=180s", timeout=195)
        # Distinct from the EKS Pod Identity runner. No AWS permissions, backend or PVC.
        lab.k("create", "serviceaccount", self.sa)
        self.grant()
        lab.bind("rfc-preview", [self.sa], [dict(apiGroups=[""], resources=["secrets"], verbs=["create"])])
        for resource in ("iacstacks", "customruns.tekton.dev"):
            require(lab.k("auth", "can-i", "patch", resource, "--subresource=status", "--as="+self.subject,
                          check=False).stdout.strip() == "no", "Runner can patch status")
        for alias in ("governed-tekton", "deny", "expire"):
            pipe = yaml.safe_load((self.examples / "pipeline.yaml").read_text())
            pipe["metadata"].update(name=alias, namespace=lab.ns)
            for task in pipe["spec"]["tasks"]:
                if task["name"] == "approval":
                    if alias == "expire":
                        task["timeout"] = "40s"
                    continue
                step = task["taskSpec"]["steps"][0]
                step["image"] = validate_image(lab)
                for var in step["env"]:
                    if alias == "deny" and var["name"] == "POLICY":
                        var["value"] = "Deny"
            lab.apply(pipe)
            registered = json.dumps(lab.get("pipeline.tekton.dev", alias)["spec"], sort_keys=True, separators=(",", ":"))
            self.values["workflows"].append(dict(name=alias, engine="tekton", namespace=lab.ns,
                serviceAccountName=self.sa, pipelineRef=dict(name=alias, sha256=hashlib.sha256(registered.encode()).hexdigest()),
                contract=dict(reviewDigest=True)))
        self.values["controller"]["watchAllNamespaces"] = False
        install(lab, self.values, self.source)

    def cli(self, *args, denied=False):
        env = os.environ | {"PATH": os.environ["EKS_TERMINAL_BIN"] + ":" + os.environ["PATH"]}
        reply = command("kubectl", "iacstack", *args, "-n", self.lab.ns, env=env, check=not denied)
        if denied:
            require(reply.returncode and not reply.stdout.strip(), "Unexpected success or output")
        return reply.stdout

    def review(self, name, run):
        gate = run["approval"]
        uid = run["workflowUID"]
        raw = self.cli("plan", name).encode()
        require(raw == self.cli("artifacts", name, "--step", "plan", "--artifact", "plan").encode()
                and gate["preview"]["sha256"] == hashlib.sha256(raw).hexdigest() != gate["planID"]
                and gate["preview"]["workflowUID"] == uid, "Invalid review digest")
        require("approval" in self.cli("steps", name), "Missing native gate")
        self.cli("logs", name, "--step", "plan")
        return gate["planID"]

    def customrun(self, name, x):
        lab = self.lab
        token = self.review(name, x)
        def labeled(resource):
            return json.loads(lab.k("get", resource, "-l", "tekton.dev/pipelineRun="+x["workflow"],
                                     "-o", "json").stdout)["items"]
        require(len(labeled("taskruns")) == 1 and not any(p["status"]["phase"] in {"Running", "Pending"}
                for p in labeled("pods")), "Approval holds a pending or running pod")
        gate, = labeled("customruns")
        require(gate["apiVersion"] == "tekton.dev/v1beta1" and gate["metadata"]["uid"] ==
                x["children"]["approval"], "Native approval identity mismatch")
        self.cli("retry", name, denied=True)
        def leader():
            return lab.get("lease", "iacstack-controller.iacstack.io")["spec"]["holderIdentity"].split("_")[0]
        old = leader()
        require(old.startswith("iacstack-controller-"), "Unexpected leader")
        lab.k("delete", "pod", old, "--wait=false")
        wait(lambda: leader() and leader() != old, "HA takeover missing", 100)
        require(lab.gate(name)["workflowUID"] == x["workflowUID"], "Gate changed after failover")
        progress("customrun=HA_SAME_GATE_NO_WAIT_POD")
        lab.k("delete", "rolebinding", "rfc-runner")
        try:
            self.cli("approve", name, "--plan-id", token)
            failure = wait(lambda: (r := lab.active(name)).get("retryEligible") is True and r,
                           "No eligible technical failure", 200)
            require(failure["closure"] == "Confirmed" and failure["reason"] == "ExecutionFailed" and
                    not lab.get("iacstack", name)["status"].get("claim"), "Claimed or uncertain")
        finally:
            self.grant()
        self.cli("retry", name, "--execution-uid", "stale", denied=True)
        uid = x["workflowUID"]
        retry = json.loads(self.cli("retry", name, "--execution-uid", uid, "-o", "json"))
        q = lab.get("iacstackretryrequest", retry["name"])
        tamper = lab.k("patch", "iacstackretryrequest", retry["name"], "--type=merge", "-p",
                       json.dumps({"spec":{"workflowUID":"wrong-execution-uid"}}), check=False)
        require(tamper.returncode and lab.get("iacstackretryrequest", retry["name"])["spec"] == q["spec"],
                "Mutable retry request")
        fresh = lab.gate(name, after=x["sequence"])
        self.cli("retry", name, "--execution-uid", uid, denied=True)
        next_token = self.review(name, fresh)
        require(next_token != token and fresh["workflowUID"] != uid and fresh["sequence"] == x["sequence"] + 1,
                "Duplicate attempt or reused plan")
        self.cli("approve", name, "--plan-id", token, denied=True)
        self.cli("approve", name, "--plan-id", next_token)
        result = lab.done(name, "RunSucceeded", after=x["sequence"])
        wait(lambda: lab.get("iacstackretryrequest", retry["name"])["status"]["phase"] == "Succeeded",
             "No final retry receipt", 50)
        require(result["requestResultReason"] == "Verified" and
                lab.get("iacstackrunrequest", "run-"+name)["status"]["phase"] == "Failed" and
                lab.get("iacstack", name)["status"]["claim"]["workflow"] == fresh["workflow"], "Wrong result")
        evidence(lab, name, failed=uid, retry=q["metadata"]["uid"], verified=fresh["workflowUID"])

    def run(self, case):
        lab = self.lab
        stack = yaml.safe_load((self.examples / "day2.yaml").read_text())
        stack["metadata"].update(name=case, namespace=lab.ns)
        if case in {"deny", "expire"}:
            stack["spec"]["workflowRef"]["name"] = case
        lab.apply(stack)
        lab.names.append(case)
        self.cli("run", case, "--name", "run-"+case, "--input", "message=reviewed", "-o", "json")
        if case != "deny":
            x = lab.gate(case)
            if case == "customrun":
                return self.customrun(case, x)
            if case == "cancel":
                lab.patch(case, suspend=True)
            elif case == "decline":
                self.cli("reject", case, "--plan-id", self.review(case, x))
            elif case == "tamper":
                secret = "review-" + x["workflow"]
                lab.k("delete", "secret", secret)
                lab.k("create", "secret", "generic", secret, "--from-literal=plan=altered")
                self.cli("plan", case, denied=True)
                self.cli("approve", case, "--plan-id", x["approval"]["planID"], denied=True)
                self.cli("reject", case, "--plan-id", x["approval"]["planID"])
        result = wait(lambda: (r := lab.active(case)).get("closure") == "Confirmed" and r, "Missing closure", 240)
        require(result["reason"] != "Verified" and not lab.get("iacstack", case)["status"].get("claim")
                and not result.get("retryEligible") and "apply" not in result.get("children", {}), "Guard failed")
        if case != "deny":
            gate, = [c for c in json.loads(lab.k("get", "customruns", "-o", "json").stdout)["items"]
                     if c["metadata"]["uid"] == result["children"]["approval"]]
            condition = gate["status"]["conditions"][0]
            require(condition["status"] == "False", "Gate not refused")
            if case in ("expire", "cancel"):
                require(condition["reason"] == ("CustomRunTimeout" if case == "expire" else "CustomRunCancelled"),
                        "Wrong terminal reason")
        evidence(lab, case, uid=result["workflowUID"], result=result["reason"])

    def close(self):
        # Only this run's namespace is removed. Cluster-wide components die with the session.
        pass

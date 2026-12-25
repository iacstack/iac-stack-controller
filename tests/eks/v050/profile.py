"""Protected v050 companions; exact candidate examples, one owned EKS session."""
import json
import os
from pathlib import Path
import time
import yaml

from run import body, command, require, wait

COMPANIONS = ("v050-ondemand", "v050-observability")
DAY2_NAMESPACES = ("day2-operations", "day2-targets")
TERMINAL = {"Succeeded", "Failed", "Blocked", "Rejected", "Cancelled", "Expired"}

def selected_cases(baseline, suite, profile):
    return tuple(baseline) + (COMPANIONS if profile == "v050" and suite == "full" else ())

def assert_terminal_replay(original, view, observed):
    status = original["status"]
    require(view["submission"] == "Existing" and view["controllerObserved"] is True
            and status["phase"] == view["phase"] == "Succeeded"
            and view["uid"] == original["metadata"]["uid"] == observed["metadata"]["uid"]
            and view["stack"]["uid"] == original["spec"]["stackRef"]["uid"]
            and view["stack"]["generation"] == original["spec"]["stackRef"]["generation"]
            and view["closure"] == status["closure"] == "Confirmed" and view["finishedAt"]
            and view["workflow"]["uid"] == status["workflow"]["uid"]
            and view["sequence"] == status["sequence"] and view["attempt"] == status["attempt"]
            and view["intentHash"] == status["intentHash"] and observed["status"] == status
            and "runtimeOverrides" not in view,
            "Terminal replay lost its immutable receipt or exposed input values")


def assert_refused_key(view):
    require(view["phase"] == "Rejected" and view["reason"] == "InvalidOverrides"
            and view["invalidKey"] == "workflow" and view["closure"] == "NotStarted"
            and "workflow" not in view and "sequence" not in view and "runtimeOverrides" not in view,
            "Unsafe override was not diagnosed before reservation")


def assert_conflict(response, before, after):
    # The public CLI maps server-side conflicts to exitOperational. Invalid
    # local arguments would return 2 without proving the request exists.
    require(response.returncode == 5 and "Conflict: existing request payload" in response.stderr and
            not response.stdout.strip() and before["metadata"]["uid"] == after["metadata"]["uid"] and
            before["spec"] == after["spec"], "Divergent payload was not a verified conflict")


def assert_immutable_rejection(response, before, after):
    admission = response.stderr.lower()
    require(response.returncode != 0 and ("cannot be changed" in admission or "immutable" in admission) and before == after,
            "Immutable CEL rejection and unchanged request spec were not observed")

def assert_prepare_rejection(request, workflow, before, target):
    status = request.get("status", {})
    require(status.get("phase") == "Blocked" and status.get("reason") == "InvalidExecutionContract",
            "Early prepare refusal did not fail closed before required binding")
    require(status.get("workflow", {}).get("uid") and workflow["metadata"]["uid"] == status["workflow"]["uid"] and
            workflow.get("status", {}).get("phase") in {"Failed", "Error"}, "Prepare failure workflow identity/terminal state unproven")
    nodes = list(workflow["status"].get("nodes", {}).values())
    require(nodes and any(n.get("displayName") == "prepare" and n.get("phase") in {"Failed", "Error"} for n in nodes),
            "Prepare failure was not positively observed")
    require(not any(n.get("displayName") in {"authorize", "apply"} and n.get("phase") not in {"Skipped", "Omitted"} for n in nodes),
            "Prepare refusal entered authorization or Apply")
    require(target.get("data", {}).get("agent") == "absent" and
            target.get("metadata", {}).get("uid") == before.get("metadata", {}).get("uid") and
            target.get("metadata", {}).get("resourceVersion") == before.get("metadata", {}).get("resourceVersion") and
            target.get("data") == before.get("data") and before.get("metadata", {}).get("uid") and
            before.get("metadata", {}).get("resourceVersion"), "Prepare refusal changed/recreated its target or the before-snapshot is missing")

def assert_nochanges(request, workflow, target):
    binding = request["status"]["workflow"]
    require(binding.get("uid") and workflow["metadata"]["uid"] == binding["uid"] and
            workflow.get("status", {}).get("phase") == "Succeeded", "NoChanges workflow identity/terminal state unproven")
    nodes = list(workflow["status"].get("nodes", {}).values())
    require(nodes, "NoChanges workflow has no observed nodes")
    for name in ("authorize", "apply"):
        found = [n for n in nodes if n.get("displayName") == name]
        require(len(found) == 1 and found[0].get("phase") in {"Skipped", "Omitted"}, "NoChanges did not positively observe skipped " + name)
    for name in ("prepare", "verify"):
        require(any(n.get("displayName") == name and n.get("phase") == "Succeeded" for n in nodes), "NoChanges did not observe successful " + name)
    outputs = {p["name"]:p["value"] for p in workflow["status"].get("outputs", {}).get("parameters", [])}
    result = json.loads(outputs.get("execution-result", "{}"))
    require(result.get("outcome") == "NoChanges" and result.get("intentHash") == request["status"]["intentHash"], "NoChanges output is absent or not bound to this request")
    prepare = next(n for n in nodes if n.get("displayName") == "prepare" and n.get("phase") == "Succeeded")
    parameters = {p["name"]:p["value"] for p in prepare.get("outputs", {}).get("parameters", [])}
    context = json.loads(parameters.get("context", "{}"))
    require(context.get("needs_change") is False and context.get("target_uid") == target["metadata"]["uid"] and
            context.get("resource_version") == target["metadata"]["resourceVersion"] and target["data"]["agent"] == "installed", "Read-only verification changed or did not bind the actual target")

class Qualification:
    def __init__(self, lab):
        self.lab = lab
        self.candidate = Path(os.environ["EKS_CANDIDATE_DIR"])
        self.owner = lab.run_id
        self.created = []
        self.labels = {"iacstack.io/eks-test-run": self.owner}
        self.observation = None

    def configure(self, values):
        registration = yaml.safe_load((self.candidate / "examples/day2-ondemand/controller-values.yaml").read_text())
        require(set(registration) == {"workflows"}, "Day2 registration must not replace global Helm settings")
        require(values.get("replicaCount", 2) == 2 and values["controller"].get("watchAllNamespaces", True), "v050 qualification requires default HA/watch-all mode")
        # The chart creates alias-scoped RBAC; namespaces must exist BEFORE Helm.
        # Created namespaces remain owned by this object and its finally cleanup.
        for namespace in DAY2_NAMESPACES:
            self.namespace(namespace)
        values["workflows"].extend(registration["workflows"])

    def k(self, ns, *args, **kwargs):
        return command("kubectl", "-n", ns, *args, **kwargs)

    def get(self, ns, resource, name):
        return json.loads(self.k(ns, "get", resource, name, "-o", "json").stdout)

    def apply(self, *objects):
        command("kubectl", "apply", "-f", "-", data=json.dumps({"apiVersion": "v1", "kind": "List", "items": objects}))

    def namespace(self, name):
        require(name in DAY2_NAMESPACES or name == self.lab.ns + "-obs", "Namespace outside companion scope")
        old = command("kubectl", "get", "namespace", name, "--ignore-not-found", "-o", "json").stdout.strip()
        if old:
            require(name in self.created and json.loads(old)["metadata"].get("labels", {}).get("iacstack.io/eks-test-run") == self.owner, "Refusing to adopt an existing companion namespace")
            return
        command("kubectl", "create", "-f", "-", data=json.dumps({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": name, "labels": self.labels}}))
        self.created.append(name)

    def cli(self, *args, check=True):
        env = os.environ | {"PATH": os.environ["EKS_TERMINAL_BIN"] + ":" + os.environ["PATH"]}
        return command("kubectl", "iacstack", *args, "-n", "day2-operations", env=env, check=check)

    def requests(self):
        return json.loads(self.k("day2-operations", "get", "iacstackrunrequests", "-o", "json").stdout)["items"]

    def request(self, name):
        return self.get("day2-operations", "iacstackrunrequest", name)

    def run(self, name, target, operation, check=True):
        return self.cli("run", "local-day2", "--name", name, "--input", "instance_id=" + target, "--input", "operation=" + operation, check=check)

    def finished(self, name, phase="Succeeded"):
        def terminal():
            row = self.request(name)
            status = row.get("status", {})
            if status.get("phase") not in TERMINAL: return None
            require(status["phase"] == phase, "RunRequest terminal result differs: " + name)
            return row
        return wait(terminal, "RunRequest did not finish: " + name, 300)

    def target(self, name):
        return self.get("day2-targets", "configmap", name)

    def workflow_count(self):
        return len(json.loads(self.k("day2-operations", "get", "workflows", "-o", "json").stdout)["items"])

    def create_request(self, name, *, inputs=None, changes=None, actor=None):
        stack = self.get("day2-operations", "iacstack", "local-day2")
        ref = {"name": "local-day2", "uid": stack["metadata"]["uid"], "generation": stack["metadata"]["generation"], "revisionAnnotation": stack["metadata"].get("annotations", {}).get("iacstack.io/revision", "")}
        ref.update(changes or {})
        item = body("IaCStackRunRequest", name, "day2-operations", "iacstack.io/v1alpha1", spec={"stackRef": ref, "runtimeOverrides": inputs or {}})
        prefix = ["--as=system:serviceaccount:" + self.lab.ns + ":outsider"] if actor else []
        return self.k("day2-operations", *prefix, "create", "--validate=strict", "-f", "-", data=json.dumps(item), check=not actor)

    def ondemand(self):
        lab = self.lab
        deployment = lab.get("deployment", "iacstack-controller")
        require(deployment["spec"]["replicas"] == 2, "Expected two controller replicas")
        for ns in DAY2_NAMESPACES: self.namespace(ns)
        source = self.candidate / "examples/day2-ondemand"
        # Same setup and workflow as the public reader, only the documented image substitution.
        command("kubectl", "apply", "-f", str(source / "setup.yaml"))
        workflow = (source / "workflow.yaml").read_text()
        require(workflow.count("REPLACE_WITH_RUNNER_IMAGE") == 1, "Unexpected runner-image substitution contract")
        command("kubectl", "apply", "-f", "-", data=workflow.replace("REPLACE_WITH_RUNNER_IMAGE", lab.images[lab.engine]))
        command("kubectl", "apply", "-f", str(source / "stack.yaml"))
        wait(lambda: any(c.get("type") == "Idle" and c.get("status") == "True" for c in self.get("day2-operations", "iacstack", "local-day2").get("status", {}).get("conditions", [])), "OnDemand did not become idle", 120)
        require(self.workflow_count() == 0, "OnDemand creation automatically executed")
        require(self.target("local-a")["data"]["agent"] == "absent", "Initial target changed")
        # Queue while only this installation is stopped. No stack-generation edit invalidates the requests.
        lab.k("scale", "deployment/iacstack-controller", "--replicas=0")
        try:
            wait(lambda: not json.loads(lab.k("get", "pods", "-l", "app=iacstack-controller", "-o", "json").stdout)["items"], "Controller did not stop", 120)
            for name, target, operation in [("v050-01-install-a", "local-a", "install"), ("v050-02-verify-a", "local-a", "verify"), ("v050-03-install-b", "local-b", "install")]:
                self.run(name, target, operation)
            first = self.request("v050-01-install-a")
            self.run("v050-01-install-a", "local-a", "install")
            require(self.request("v050-01-install-a")["metadata"]["uid"] == first["metadata"]["uid"], "Idempotent submission replaced the request")
            conflict = self.run("v050-01-install-a", "local-a", "verify", check=False)
            assert_conflict(conflict, first, self.request("v050-01-install-a"))
            mutation = self.k("day2-operations", "patch", "iacstackrunrequest", "v050-01-install-a", "--type=merge", "-p", json.dumps({"spec": {"runtimeOverrides": {"operation": "verify"}}}), check=False)
            assert_immutable_rejection(mutation, first["spec"], self.request("v050-01-install-a")["spec"])
        finally:
            lab.k("scale", "deployment/iacstack-controller", "--replicas=2")
            lab.k("rollout", "status", "deployment/iacstack-controller", "--timeout=180s", timeout=200)
        active = wait(lambda: (r := self.request("v050-01-install-a")).get("status", {}).get("phase") in {"Accepted", "Running"} and r.get("status", {}).get("workflow", {}).get("uid") and r, "No UID-bound active request observable before restart", 180)
        bound = active["status"]["workflow"]
        lab.k("rollout", "restart", "deployment/iacstack-controller")
        lab.k("rollout", "status", "deployment/iacstack-controller", "--timeout=180s", timeout=200)
        completed = [self.finished(name) for name in ("v050-01-install-a", "v050-02-verify-a", "v050-03-install-b")]
        require(completed[0]["status"]["workflow"] == bound, "Restart rebound the individual request")
        sequences = [x["status"]["sequence"] for x in completed]
        require(sequences == sorted(set(sequences)), "Queued individual requests coalesced or lost FIFO order")
        require(len({x["status"]["workflow"]["uid"] for x in completed}) == 3 and self.workflow_count() == 3, "Requests did not bind exactly three distinct workflows")
        for name in ("local-a", "local-b"): require(self.target(name)["data"]["agent"] == "installed", "Actual local install missing")
        verified = self.get("day2-operations", "workflow", completed[1]["status"]["workflow"]["name"])
        assert_nochanges(completed[1], verified, self.target("local-a"))
        replay = self.cli("run", "local-day2", "--name", "v050-02-verify-a", "--input",
                          "instance_id=local-a", "--input", "operation=verify", "-o", "json")
        assert_terminal_replay(completed[1], json.loads(replay.stdout), self.request("v050-02-verify-a"))
        listing = self.cli("requests", "--stack", "local-day2", "-o", "json").stdout
        detail = self.cli("request", "v050-01-install-a", "-o", "json").stdout
        require("runtimeOverrides" not in listing + detail and "intentHash" in detail, "CLI request projection exposed inputs or omitted binding")
        denied = self.create_request("v050-rbac-denied", actor=True)
        require(denied.returncode and "Forbidden" in denied.stderr, "Outsider could create an individual request")
        old_generation = self.get("day2-operations", "iacstack", "local-day2")["metadata"]["generation"]
        self.k("day2-operations", "patch", "iacstack", "local-day2", "--type=merge", "-p", json.dumps({"spec": {"inputs": {"operation": "install"}}}))
        time.sleep(8)
        require(self.workflow_count() == 3, "OnDemand spec edit automatically executed")
        for name, overrides, change in [("v050-stale-generation", {}, {"generation": old_generation}), ("v050-wrong-uid", {}, {"uid": "00000000-0000-0000-0000-000000000000"}), ("v050-wrong-revision", {}, {"revisionAnnotation": "stale"}), ("v050-outside-domain", {"instance_id": "outside-domain"}, {}), ("v050-unsafe-override", {"workflow": "other"}, {})]:
            self.create_request(name, inputs=overrides, changes=change)
            self.finished(name, "Rejected")
            if name == "v050-unsafe-override":
                assert_refused_key(json.loads(self.cli("request", name, "-o", "json").stdout))
            require(self.workflow_count() == 3, "Rejected request started a workflow")
        # A valid domain value still cannot verify an uninstalled target.
        self.k("day2-targets", "patch", "configmap", "local-b", "--type=merge", "-p", '{"data":{"agent":"absent"}}')
        before_refusal = self.target("local-b")
        self.run("v050-verify-uninstalled", "local-b", "verify")
        refused = self.finished("v050-verify-uninstalled", "Blocked")
        assert_prepare_rejection(refused, self.get("day2-operations", "workflow", refused["status"]["workflow"]["name"]), before_refusal, self.target("local-b"))
        require(self.target("local-b")["data"]["agent"] == "absent", "Failed verify mutated the target")
        # An enrolled identifier is not permission to an unenrolled resource.
        self.k("day2-targets", "label", "configmap/local-b", "iacstack.io/day2-enrolled=false", "--overwrite")
        before_refusal = self.target("local-b")
        self.run("v050-unenrolled", "local-b", "install")
        refused = self.finished("v050-unenrolled", "Blocked")
        assert_prepare_rejection(refused, self.get("day2-operations", "workflow", refused["status"]["workflow"]["name"]), before_refusal, self.target("local-b"))
        require(self.target("local-b")["data"]["agent"] == "absent", "Unenrolled target was changed")
        summary = {"profile": "v050", "scope": "local Kubernetes Day2, not EC2/SSM", "publicExampleReused": True, "queuedRequests": 3, "distinctWorkflowUIDs": 3, "restartBinding": "PASS", "rbac": "DENIED", "negativePreconditions": 5, "invalidDomainEffect": "UNCHANGED", "controllerReplicas": 2}
        (lab.output / "v050-ondemand.json").write_text(json.dumps(summary, indent=2) + "\n")

    def observability(self):
        from v050.observability import observe
        if self.lab.suite == "observability":
            # No previous cases in this fresh namespace. Exercise a real target.
            name = "compose-metric"
            self.lab.new(name, "direct")
            self.lab.done(name)
            self.lab.assert_cm(name)
        observe(self)

    def close(self):
        # Delete only namespaces created and labeled by this exact test attempt.
        errors = []
        operations_stopped = "day2-operations" not in self.created
        order = [ns for ns in reversed(self.created) if ns not in DAY2_NAMESPACES] + [ns for ns in DAY2_NAMESPACES if ns in self.created]
        for ns in order:
            try:
                require(ns != "day2-targets" or operations_stopped, "Keep target namespace until its workflows stop")
                existing = self.get(ns, "namespace", ns)
                require(existing["metadata"].get("labels", {}).get("iacstack.io/eks-test-run") == self.owner, "Companion namespace ownership changed")
                if ns == "day2-operations":
                    item = self.k(ns, "get", "iacstack", "local-day2", "--ignore-not-found", "-o", "json").stdout.strip()
                    if item:
                        require(json.loads(item)["spec"]["lifecycle"]["deletionPolicy"] == "Retain", "Unexpected Day2 teardown policy")
                        self.k(ns, "delete", "iacstack", "local-day2", "--timeout=90s", timeout=100)
                    self.k(ns, "delete", "workflows", "--all", "--cascade=foreground", "--timeout=90s", timeout=100)
                self.k(ns, "delete", "namespace", ns, "--wait=true", "--timeout=120s", timeout=135)
                if ns == "day2-operations": operations_stopped = True
            except Exception as error:
                errors.append(type(error).__name__ + ": " + ns)
        require(not errors, "Companion cleanup incomplete: " + ", ".join(errors))

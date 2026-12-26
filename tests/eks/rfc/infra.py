"""Opt-in native EKS profile. Offline construction is not runtime evidence."""

import os
import hashlib
import json

import yaml

from run import body, command, require, wait
from rfc.matrix import Matrix, install, validate_image
from rfc.tekton import Experimental
from v050.profile import Qualification, assert_conflict, assert_immutable_rejection

ROLE_PARAM = "iacstack-contract-role"
AWS_ROLES = {"plan": "v1.plan", "approval": "v1.approval", "apply": "v1.apply"}

RECIPES = (
    "direct",
    "manual",
    "opa",
    "checkov",
    "combined",
    "aws",
    "terminal",
    "adoption",
    "guards",
    "pg-production",
    "pg-invalid",
    "pg-uat",
    "pg-combined",
)
SHARED = (
    "aws-state",
    "drift-and-isolation",
    "interruption",
    "supersession",
    "apply-interruption",
    "reconciliation-triggers",
)


def stack_runs(items, namespace, name, uid):
    # The adapter binds the stack by annotations. Correlate native UIDs
    # against the receipts as well, rather than counting names or labels.
    matches = set()
    for item in items:
        metadata = item["metadata"]
        ann = metadata.get("annotations", {})
        if (ann.get("iacstack.io/namespace"), ann.get("iacstack.io/stack")) != (namespace, name):
            continue
        require(ann.get("iacstack.io/uid") == uid and metadata.get("namespace") == namespace and
                metadata.get("uid") and metadata["uid"] not in matches, "Ambiguous PipelineRun identity")
        matches.add(metadata["uid"])
    return matches


def pipeline(template, lab, recipe, image):
    require(recipe in RECIPES, "Invalid recipe")
    p = yaml.safe_load(template)
    p["metadata"].update(namespace=lab.ns, name="compose-" + recipe)
    p["spec"].pop("workspaces")
    for task in p["spec"]["tasks"]:
        # Exercise RFC 010 on the existing mutable SG case. Keep the other
        # recipes literal and leave the gate, DAG and runner commands intact.
        if recipe == "aws":
            task["params"].append(dict(name=ROLE_PARAM, value=AWS_ROLES[task["name"]]))
            if task["name"] != "approval":
                task["taskSpec"]["params"].append(dict(name=ROLE_PARAM, type="string"))
        if task["name"] == "approval":
            continue
        task.pop("workspaces")
        spec = task["taskSpec"]
        spec.pop("workspaces")
        spec["volumes"] = [dict(name="scratch", emptyDir={})]
        (step,) = spec["steps"]
        step.update(image=image, volumeMounts=[dict(name="scratch", mountPath="/workspace")])
        env = dict(
            RECIPE=recipe,
            IACSTACK_BACKEND="s3",
            IACSTACK_S3_BUCKET=lab.bucket,
            IACSTACK_S3_PREFIX=lab.s3prefix,
            IACSTACK_S3_REGION=lab.region,
            AWS_REGION=lab.region,
            AWS_EC2_METADATA_DISABLED="true",
            EXPECTED_ACCOUNT=lab.account,
            SESSION_PREFIX=lab.prefix,
            IACSTACK_E2E_NAMESPACE=lab.ns,
            TF_VAR_e2e_namespace=lab.ns,
            TF_VAR_vpc_id=lab.vpc,
            TF_VAR_test_run=lab.run_id,
            TF_VAR_lab_session=lab.session,
            POLICY_PROFILES='["kind"]',
            POLICY_ENABLED=str(recipe in {"opa", "combined"}).lower(),
        )
        if recipe.startswith("pg-"):
            env.update(
                EKS_POLICY_GATE_ENVIRONMENT="production" if recipe == "pg-production" else "uat",
                EKS_POLICY_GATE_INVALID_CONTEXT=str(recipe == "pg-invalid").lower(),
            )
        for item in step["env"]:
            if item["name"] == "PROFILE":
                item["value"] = lab.engine
            if item["name"] == "POLICY":
                item["value"] = (
                    "RequireApproval"
                    if recipe in ("manual", "aws", "terminal", "adoption", "guards")
                    else "Allow"
                )
        step["env"].extend(dict(name=k, value=v) for k, v in env.items())
    return p


def check_aws_attempt(pr, pending, completed):
    """Compare the admitted inline recipe and the two observed execution receipts."""
    tasks = pr["spec"]["pipelineSpec"]["tasks"]
    markers = {t["name"]: [p["value"] for p in t["params"] if p["name"] == ROLE_PARAM]
               for t in tasks}
    require(len(tasks) == len(AWS_ROLES) and markers == {k: [v] for k, v in AWS_ROLES.items()},
            "Expected explicit roles on the AWS fixture")
    gate = pending["approval"]
    require(pr["metadata"]["uid"] == pending["workflowUID"] == completed["workflowUID"]
            == gate["workflowUID"] == gate["preview"]["workflowUID"]
            and pending["sequence"] == completed["sequence"], "AWS attempt changed")
    before, after = pending["children"], completed["children"]
    require(before["approval"] == gate["nodeID"] == after["approval"]
            and before["plan"] == after["plan"] and not before.get("apply")
            and all(after.get(role) for role in AWS_ROLES)
            and len({after[role] for role in AWS_ROLES}) == 3, "AWS role receipts disagree")


class Infra(Experimental):
    def __init__(self, lab):
        super().__init__(
            lab,
            dict(
                defaultWorkflow="governed-tekton",
                workflows=[],
                controller=dict(stackNamespace=lab.ns, watchAllNamespaces=False),
                image=dict(zip(("repository", "digest"), lab.images["controller"].split("@"))),
            ),
        )

    def setup(self):
        lab = self.lab
        require(
            command(
                "kubectl", "get", "crd", "workflows.argoproj.io", "--ignore-not-found", "-o", "name"
            ).stdout.strip()
            == "",
            "Use a fresh Tekton-only session",
        )
        # Install digest-verified upstream Tekton and the distinct receipt-only runner.
        super().setup()
        lab.bind(
            "native-infra",
            [lab.sa],
            [
                dict(
                    apiGroups=[""],
                    resources=["configmaps"],
                    verbs=["get", "list", "watch", "create", "patch", "update", "delete"],
                ),
                dict(apiGroups=[""], resources=["secrets"], verbs=["create"]),
                dict(apiGroups=["iacstack.io"], resources=["iacstackclaims"], verbs=["create"]),
            ],
        )
        lab.bind(
            "native-review",
            ["reviewer"],
            [dict(apiGroups=["iacstack.io"], resources=["iacstackapprovals"], verbs=["create"])],
        )
        lab.apply(body("ServiceAccount", "checker", lab.ns, automountServiceAccountToken=False))
        image = validate_image(lab)
        for recipe in RECIPES:
            p = pipeline((self.examples / "terraform.yaml").read_text(), lab, recipe, image)
            lab.apply(p)
            name = p["metadata"]["name"]
            registered = json.dumps(
                lab.get("pipeline.tekton.dev", name)["spec"], sort_keys=True, separators=(",", ":")
            )
            alias = dict(
                name=name,
                engine="tekton",
                namespace=lab.ns,
                serviceAccountName=lab.sa,
                contract=dict(reviewDigest=True),
                pipelineRef=dict(name=name, sha256=hashlib.sha256(registered.encode()).hexdigest()),
            )
            if recipe == "direct":
                alias["check"] = dict(
                    image=image,
                    serviceAccountName="checker",
                    serviceAccountUID=lab.get("sa", "checker")["metadata"]["uid"],
                )
            self.values["workflows"].append(alias)
        install(lab, self.values, self.source)
        for resource in ("iacstacks", "customruns.tekton.dev"):
            require(
                lab.k(
                    "auth",
                    "can-i",
                    "patch",
                    resource,
                    "--subresource=status",
                    "--as=system:serviceaccount:" + lab.ns + ":" + lab.sa,
                    check=False,
                ).stdout.strip()
                == "no",
                "Runner status access",
            )
        lab.qualification = Qualification(lab)

    def pr(self, x):
        p = self.lab.get("pipelinerun", x["workflow"])
        require(
            p["metadata"]["uid"] == x["workflowUID"] and p["metadata"]["namespace"] == self.lab.ns,
            "Mismatched native execution",
        )
        return p

    def child(self, pr, role):
        (ref,) = [c for c in pr["status"]["childReferences"] if c["pipelineTaskName"] == role]
        require(ref["kind"] == "TaskRun", "Unexpected task kind")
        task = self.lab.get("taskrun", ref["name"])
        require(
            any(
                o.get("controller") and o["uid"] == pr["metadata"]["uid"]
                for o in task["metadata"]["ownerReferences"]
            ),
            "TaskRun not owned",
        )
        pod = self.lab.get("pod", task["status"]["podName"])
        require(
            any(
                o.get("controller") and o["uid"] == task["metadata"]["uid"]
                for o in pod["metadata"]["ownerReferences"]
            ),
            "Pod not owned",
        )
        return task, pod

    def apply_pod(self, x):
        if not self.lab.active("compose-apply-interrupt").get("children", {}).get("apply"):
            return None
        task, pod = self.child(self.pr(x), "apply")
        require(
            self.lab.active("compose-apply-interrupt")["children"]["apply"] == task["metadata"]["uid"],
            "Unpinned apply child",
        )
        return pod["metadata"]["name"] if pod["status"]["phase"] == "Running" else None

    def read_only(self, status):
        p = self.lab.get("pipelinerun", status["workflow"])
        require(
            status["engine"] == "tekton"
            and p["metadata"]["uid"] == status["workflowUID"]
            and len(p["status"]["childReferences"]) == 1,
            "Invalid check binding",
        )
        _, pod = self.child(p, "check")
        require(
            pod["spec"]["automountServiceAccountToken"] is False
            and pod["spec"]["serviceAccountName"] == "checker",
            "Unsafe check identity",
        )

    def refused(self, x):
        p = self.pr(x)
        # A policy denial is a successfully evaluated plan in Tekton.
        # Require a native terminal condition and prove that no mutation ran.
        state = p["status"]["conditions"][0]["status"]
        require(
            state in {"True", "False"}
            and not any(c["pipelineTaskName"] == "apply" for c in p["status"].get("childReferences", [])),
            "Unexpected Apply",
        )
        if state == "True":
            plan, _ = self.child(p, "plan")
            (decision,) = [r["value"] for r in plan["status"]["results"] if r["name"] == "decision"]
            require(
                decision == "Deny" and x["result"] == "ReconcileBlocked", "Unexpected successful pipeline"
            )

    def infrastructure(
        self,
        recipe,
        message="reference-configuration",
        *,
        label=None,
        review=False,
        deny=False,
        reject=False,
        invalid=False,
    ):
        lab = self.lab
        name = "compose-" + (label or recipe)
        lab.new(name, recipe, message)
        if review:
            x = lab.gate(name)
            require(
                not lab.cm(name) and not lab.get("iacstack", name)["status"].get("claim"), "Early mutation"
            )
            self.review(name, x)
            self.cli("approve", name, "--plan-id", "0" * 64, denied=True)
            if recipe == "terminal":
                self.cli("approve", name, "--plan-id", x["approval"]["planID"])
            else:
                lab.submit(name, x, "Reject" if reject else "Approve")
        x = lab.done(name, "Failed" if invalid else "ReconcileBlocked" if deny or reject else "Ready")
        lab.no_lock(name)
        if deny or reject or invalid:
            self.refused(x)
            lab.state_absent(name)
            require(not lab.cm(name), "Unexpected target")
            return
        require(
            x["reason"] == "Verified"
            and self.pr(x)["status"]["conditions"][0]["status"] == "True"
            and lab.get("iacstack", name)["status"]["claim"]["workflowUID"] == x["workflowUID"],
            "No verified claim",
        )
        lab.assert_cm(name, message)
        version = lab.state(name)
        if recipe == "adoption":
            # Native adoption assertion: distinct owned TaskRuns, gate, sealed plan and runner.
            pr = self.pr(x)
            require(
                {c["pipelineTaskName"] for c in pr["status"]["childReferences"]}
                == {"plan", "approval", "apply"},
                "Missing adoption stages",
            )
            for role in ("plan", "apply"):
                task, pod = self.child(pr, role)
                require(
                    task["metadata"]["uid"] == x["children"][role]
                    and pod["spec"]["serviceAccountName"] == lab.sa,
                    "Changed adoption binding",
                )
        if recipe == "combined":
            lab.patch(name, inputs={"message": "deny-me"})
            self.refused(lab.done(name, "ReconcileBlocked", after=x["sequence"]))
            lab.assert_cm(name, message)
            require(lab.state(name) == version, "Denied update changed state")

    def run(self, case):
        lab = self.lab
        if case in SHARED:
            return getattr(lab, case.replace("-", "_"))()
        if case in ("impact", "window"):
            return Matrix(lab, self.values).run(case)
        if case == "v050-observability":
            return lab.qualification.observability()
        if case == "v050-ondemand":
            # Exercise three distinct managed requests against the actual AWS-backed integration.
            name = "compose-requests"
            stack = body(
                "IaCStack",
                name,
                lab.ns,
                "iacstack.io/v1alpha1",
                spec=dict(
                    workflowRef=dict(name="compose-manual"),
                    reconciliation=dict(mode="OnDemand"),
                    sourceRef=dict(
                        repository="https://github.com/iacstack/iac-stack-controller.git",
                        version=lab.sha,
                        path="website/static/examples/quickstart/module",
                    ),
                    inputs=dict(message="first"),
                    allowedOverrides=dict(message=dict(enum=["first", "second"])),
                ),
            )
            lab.bind(
                "request-read",
                [lab.sa],
                [
                    dict(
                        apiGroups=["iacstack.io"],
                        resources=["iacstacks"],
                        resourceNames=[name],
                        verbs=["get"],
                    )
                ],
            )
            lab.apply(stack)
            lab.names.append(name)
            current = wait(
                lambda: (s := lab.get("iacstack", name))
                and any(
                    c.get("type") == "Idle" and c.get("status") == "True"
                    for c in s.get("status", {}).get("conditions", [])
                )
                and s,
                "No idle stack",
                120,
            )

            def runs():
                items = json.loads(lab.k("get", "pipelinerun", "-o", "json").stdout)["items"]
                return stack_runs(items, lab.ns, name, current["metadata"]["uid"])

            require(not runs(), "Automatic execution of OnDemand stack")
            receipts = []
            for idx, msg in enumerate(("first", "first", "second")):
                q = name + str(idx)
                args = ("run", name, "--name", q, "--input", "message=" + msg, "-o", "json")
                self.cli(*args)
                original = lab.get("iacstackrunrequest", q)
                self.cli(*args)
                require(
                    lab.get("iacstackrunrequest", q)["metadata"]["uid"] == original["metadata"]["uid"],
                    "Duplicate request",
                )
                if idx == 0:
                    env = os.environ | {"PATH": os.environ["EKS_TERMINAL_BIN"] + ":" + os.environ["PATH"]}
                    response = command(
                        "kubectl",
                        "iacstack",
                        "run",
                        name,
                        "--name",
                        q,
                        "--input",
                        "message=second",
                        "-n",
                        lab.ns,
                        "-o",
                        "json",
                        check=False,
                        env=env,
                    )
                    assert_conflict(response, original, lab.get("iacstackrunrequest", q))
                    mutation = lab.k(
                        "patch",
                        "iacstackrunrequest",
                        q,
                        "--type=merge",
                        "-p",
                        json.dumps({"spec": {"runtimeOverrides": {"message": "second"}}}),
                        check=False,
                    )
                    assert_immutable_rejection(
                        mutation, original["spec"], lab.get("iacstackrunrequest", q)["spec"]
                    )
                receipts.append(q)
            active = lab.gate(name)
            lab.k("rollout", "restart", "deployment/iacstack-controller")
            lab.k("rollout", "status", "deployment/iacstack-controller", "--timeout=180s", timeout=200)
            require(lab.active(name)["workflowUID"] == active["workflowUID"], "Request rebound on restart")
            sequences = []
            ids = set()
            for q in receipts:

                def check():
                    status = lab.get("iacstackrunrequest", q).get("status", {})
                    x = lab.active(name)
                    if (
                        status.get("workflow", {}).get("uid") == x.get("workflowUID")
                        and x.get("approval", {}).get("pending")
                        and x["workflowUID"] not in ids
                    ):
                        ids.add(x["workflowUID"])
                        lab.submit(name, x)
                    return (
                        status
                        if status.get("phase") in ("Succeeded", "Blocked", "Failed", "Rejected")
                        else None
                    )

                result = wait(check, "OnDemand request never closed")
                require(result["phase"] == "Succeeded", "OnDemand failed")
                ids.add(result["workflow"]["uid"])
                sequences.append(result["sequence"])
            require(
                len(ids) == 3 and runs() == ids and sequences == sorted(set(sequences)),
                "Coalesced or reordered requests",
            )
            ref = dict(
                name=name, uid=current["metadata"]["uid"], generation=current["metadata"]["generation"]
            )
            outsider = "system:serviceaccount:" + lab.ns + ":outsider"
            require(
                lab.k(
                    "auth", "can-i", "create", "iacstackrunrequests", "--as=" + outsider, check=False
                ).stdout.strip()
                == "no",
                "Outsider could enqueue a request",
            )
            for suffix, pin, inputs in [
                ("uid", {"uid": "00000000-0000-0000-0000-000000000000"}, {}),
                ("revision", {"revisionAnnotation": "stale"}, {}),
                ("generation", {"generation": ref["generation"] + 1}, {}),
                ("override", {}, {"message": "outside"}),
                ("unsafe", {}, {"workflow": "other"}),
            ]:
                request = "bad-" + suffix
                lab.apply(
                    body(
                        "IaCStackRunRequest",
                        request,
                        lab.ns,
                        "iacstack.io/v1alpha1",
                        spec=dict(stackRef=ref | pin, runtimeOverrides=inputs),
                    )
                )
                wait(
                    lambda: lab.get("iacstackrunrequest", request).get("status", {}).get("phase")
                    == "Rejected",
                    "Request did not fail closed",
                )
            require(runs() == ids, "Rejected request changed the PipelineRun set")
            lab.assert_cm(name, "second")
            return
        if case == "policy-gate":
            self.infrastructure("pg-uat", label="pg-allow")
            self.infrastructure("pg-production", label="pg-review", review=True)
            self.infrastructure("pg-uat", "review-me", label="pg-reject", review=True, reject=True)
            self.infrastructure("pg-uat", "deny-me", label="pg-deny", deny=True)
            self.infrastructure("pg-invalid", label="pg-error", invalid=True)
            return self.infrastructure("pg-combined")
        if case == "approval-guards":
            return lab.approval_guards()
        if case in RECIPES:
            return self.infrastructure(
                case,
                "review-me" if case == "opa" else "reference-configuration",
                review=case in ("manual", "terminal", "opa", "adoption"),
            )
        return super().run(case)

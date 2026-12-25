#!/usr/bin/env python3
"""Run release evidence against a private, pre-created EKS session."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import time
import traceback

import yaml

# The EKS-only workspace adapter lives beside this suite.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from policy_gate import CONFIGMAP as POLICY_GATE_CONFIGMAP, FIXTURE as POLICY_GATE_FIXTURE
from policy_gate import PINNED_FILES as POLICY_GATE_FILES, VARIANTS as POLICY_GATE_VARIANTS
from policy_gate import STACK_NAMES as POLICY_GATE_STACK_NAMES
from policy_gate import add_plan_export, configure as configure_policy_gate

BASE = Path("examples/composable-pipeline")
NAMES = ("direct", "manual", "opa", "checkov", "combined")
CASES = {
    "smoke": ("direct", "aws-state", "terminal"),
    "pipelines": NAMES,
    "regression": ("approval-guards", "drift-and-isolation", "aws-state"),
    "interruption": ("interruption",),
    "adoption": ("adoption",),
    "terminal": ("terminal",),
    "supersession": ("supersession",),
    "apply-interruption": ("apply-interruption",),
    "policy-gate": ("policy-gate",),
    "reconciliation-triggers": ("reconciliation-triggers",),
}
ALL = tuple(dict.fromkeys(case for cases in CASES.values() for case in cases))
CASES["full"] = ALL
CASES["tekton-native"] = ALL + ("v050-ondemand", "v050-observability", "impact", "window",
                                "customrun", "decline", "deny", "expire", "cancel", "tamper")
# Separate dispatches reuse the same EKS session. Experimental Tekton cannot
# short-circuit either cumulative Argo suite.
CASES.update(rfc=("upgrade", "impact", "window"), impact=("impact",), window=("window",),
             operations=("v050-ondemand", "v050-observability"),
             observability=("v050-observability",), day2=("v050-ondemand",),
             tekton=("customrun", "decline", "deny", "expire", "cancel", "tamper"))
AWS_MODULE = "tests/eks/suite/aws"
INTERRUPTION_MODULE = "tests/eks/suite/interruption"
KIND_MODULE = "website/static/examples/quickstart/module"
RUNNER_PREFLIGHT = """\
failed=0
probe() {
  name="$1"; shift
  if aws --cli-connect-timeout 5 --cli-read-timeout 10 "$@" >/dev/null; then
    printf 'runner-read %s PASS\\n' "$name"
  else
    printf 'runner-read %s FAIL\\n' "$name"
    failed=1
  fi
}
probe ec2:DescribeVpcs ec2 describe-vpcs --vpc-ids "$LAB_VPC"
probe ec2:DescribeSecurityGroups ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC" --max-results 5
probe ec2:DescribeNetworkInterfaces ec2 describe-network-interfaces --filters "Name=vpc-id,Values=$LAB_VPC" --max-results 5
probe s3:GetBucketLocation s3api get-bucket-location --bucket "$LAB_BUCKET" --expected-bucket-owner "$LAB_ACCOUNT"
exit "$failed"
"""


def require(condition, message):
    if not condition:
        raise AssertionError(message)


PROGRESS_CONTEXT = ("lab", "setup")
KUBE_COMMANDS = frozenset(("get", "apply", "create", "patch", "delete", "wait", "logs",
                           "auth", "rollout", "scale", "config", "kustomize", "annotate"))
AWS_COMMANDS = {
    "sts": ("get-caller-identity",),
    "eks": ("describe-cluster", "create-pod-identity-association", "delete-pod-identity-association",
            "list-pod-identity-associations", "describe-pod-identity-association"),
    "s3api": ("head-object", "list-objects-v2"),
    "ec2": ("describe-security-groups", "delete-security-group"),
}
RUN_PHASES = frozenset(("Pending", "Running", "Waiting", "Applying", "AuthorizationRequested",
                       "Succeeded", "Failed", "Error", "Cancelled", "Rejected", "Ready",
                       "Destroyed", "ReconcileBlocked"))


def progress(message):
    # This descriptor is reserved by the workflow for allowlisted status only.
    # Never attach CLI args, Pod text, configuration or credentials.
    if os.getenv("EKS_PROGRESS_FD") == "3":
        try:
            os.write(3, f"[eks] engine={PROGRESS_CONTEXT[0]} case={PROGRESS_CONTEXT[1]} {message}\n".encode())
        except OSError:
            pass  # Missing/broken progress stream must not change test semantics.


def command_label(args):
    tool = Path(args[0]).name
    rest = list(args[1:])
    if tool == "kubectl":
        if rest[:1] == ["-n"]:
            rest = rest[2:]
        if rest and rest[0].startswith("--as="):
            rest = rest[1:]
        if len(rest) >= 2 and rest[0] == "iacstack" and rest[1] in (
                "plan", "steps", "artifacts", "logs", "approve", "reject"):
            return f"kubectl iacstack {rest[1]}"
        return f"kubectl {rest[0]}" if rest and rest[0] in KUBE_COMMANDS else "kubectl"
    if tool == "aws":
        if rest[:1] == ["--region"]:
            rest = rest[2:]
        if len(rest) >= 2 and rest[1] in AWS_COMMANDS.get(rest[0], ()):
            return f"aws {rest[0]} {rest[1]}"
        return "aws"
    if tool == "helm":
        return f"helm {rest[0]}" if rest and rest[0] in ("upgrade", "uninstall") else "helm"
    return {"curl": "review-artifact request", "python3": "verify adoption workflow"}.get(tool, "external command")


def command(*args, data=None, check=True, timeout=180, env=None):
    name = command_label(args)
    visible = name != "kubectl get"  # Successful polling can run hundreds of times.
    started = time.monotonic()
    if visible:
        progress(f"command={name!r} status=START")
    try:
        p = subprocess.run(args, input=data, text=True, capture_output=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        status = "TIMEOUT" if isinstance(exc, subprocess.TimeoutExpired) else "START_ERROR"
        progress(f"command={name!r} status={status} elapsed_s={time.monotonic()-started:.2f}")
        raise
    if visible or p.returncode:
        status = "PASS" if not p.returncode else ("FAIL" if check else "PROBE_NONZERO")
        progress(f"command={name!r} status={status} elapsed_s={time.monotonic()-started:.2f} exit={p.returncode}")
    if check and p.returncode:
        # The caller redirects all output to the private directory.
        raise RuntimeError(f"{args[0]} exited {p.returncode}: {p.stdout}\n{p.stderr}")
    return p


def artifact_http_status(stderr):
    match = re.search(r"(?m)^iacstack_http=([1-5][0-9]{2}|000)$", stderr)
    return match[1] if match else "unavailable"


def argo_logged_workflow_rbac_denial(log, workflow, namespace):
    # Argo 4.1.7's live artifact route maps a failed Workflow GET to HTTP 500:
    # server/artifacts/artifact_server.go, GetArtifactFile.
    # Require the corresponding Kubernetes denial for this exact subject and workflow.
    identity = f"system:serviceaccount:{namespace}:outsider"
    for line in log.splitlines():
        normalized = line.replace(r'\"', '"')
        markers = ('Artifact Server returned internal error',
                   f'workflows.argoproj.io "{workflow}" is forbidden',
                   f'User "{identity}"', 'cannot get resource "workflows"',
                   'in API group "argoproj.io"', f'in the namespace "{namespace}"')
        if all(marker in normalized for marker in markers):
            return True
    return False


def body(kind, name, namespace, api="v1", **fields):
    return dict(apiVersion=api, kind=kind, metadata={"name": name, "namespace": namespace}, **fields)


def configmap(name, namespace, fields):
    return body("ConfigMap", name, namespace, data=fields)


def wait(probe, title, max_seconds=900):
    deadline = time.monotonic() + max_seconds
    while time.monotonic() < deadline:
        if value := probe():
            return value
        time.sleep(3)
    raise TimeoutError(title)


def assert_same_drift_review(before, status):
    run = status["execution"]
    old, current = before["approval"], run["approval"]
    require(run["closure"] == "Active" and run["approvalState"] == "Pending" and current["pending"]
            and not run.get("cancelling") and not status.get("claim")
            and all(before[k] == run[k] for k in
                    ("trigger", "sequence", "attempt", "intentHash", "workflow", "workflowUID"))
            and all(old[k] and old[k] == current[k] for k in ("workflowUID", "nodeID", "planID", "recordName"))
            and current["workflowUID"] == run["workflowUID"]
            and old["preview"]["sha256"] == current["preview"]["sha256"],
            "Operational edit replaced or advanced a pending drift review")


class Lab:
    def __init__(self):
        self.engine = os.environ["EKS_TEST_ENGINE"]
        require(self.engine in ("terraform", "tofu"), "Unsupported engine")
        self.region = os.environ["AWS_REGION"]
        self.account = os.environ["AWS_ACCOUNT_ID"]
        self.cluster = os.environ["EKS_CLUSTER_NAME"]
        self.bucket = os.environ["EKS_LAB_BUCKET"]
        self.role = os.environ["EKS_RUNNER_ROLE_ARN"]
        self.vpc = os.environ["EKS_VPC_ID"]
        self.session = os.environ["EKS_SESSION_ID"]
        self.run_id = os.environ["EKS_TEST_RUN_ID"]
        self.prefix = os.environ["EKS_SESSION_PREFIX"]
        self.sha = os.environ["GITHUB_SHA"]
        self.output = Path(os.environ["EKS_TEST_OUTPUT_DIR"])
        self.s3prefix = f"{self.prefix}/state/{self.run_id}"
        self.ns = f"iacstack-e2e-{self.run_id}"
        self.sa = "iacstack-e2e-runner"
        self.association = None
        self.namespace_created = False
        self.release = False
        self.names = []
        self.reported_phase = {}
        self.qualification = None
        self.suite = os.environ.get("EKS_TEST_SUITE")
        self.extension = None
        require(re.fullmatch(r"iacstack-e2e-[0-9]+-[0-9]+-(tofu|terraform)", self.ns), "Unsafe test namespace")
        require(len(self.ns) <= 63 and re.fullmatch(r"[a-z][a-z0-9-]{3,23}", self.session), "Invalid lab session")
        require(self.prefix == f"iacstack-eks-e2e/{self.session}", "Invalid lab prefix")
        require(re.fullmatch(r"vpc-[0-9a-f]+", self.vpc), "Invalid VPC")
        require(re.fullmatch(r"[0-9a-f]{40}", self.sha), "Expected immutable candidate SHA")
        require(re.fullmatch(r"[0-9]{12}", self.account), "Invalid lab account")
        require(self.role.startswith(f"arn:aws:iam::{self.account}:role/"), "Runner role outside lab account")
        self.images = {name: os.environ[f"EKS_{name.upper()}_IMAGE"] for name in ("controller", self.engine)}
        self.policy_gate_image = None
        if "policy-gate" in CASES.get(os.environ.get("EKS_TEST_SUITE"), ()):
            self.policy_gate_image = os.environ.get("EKS_POLICY_GATE_IMAGE", "")
            require(self.policy_gate_image, "Missing pinned Policy Gate image")
        for image in [*self.images.values(), *([self.policy_gate_image] if self.policy_gate_image else [])]:
            require(re.fullmatch(
                re.escape(f"{self.account}.dkr.ecr.{self.region}.amazonaws.com/iacstack-e2e")
                + r"@sha256:[0-9a-f]{64}", image), "Expected immutable candidate image in lab ECR")

    def k(self, *args, **kwargs):
        return command("kubectl", "-n", self.ns, *args, **kwargs)

    def a(self, *args, **kwargs):
        return command("aws", "--region", self.region, *args, **kwargs)

    def apply(self, *objs):
        self.k("apply", "-f", "-", data=json.dumps({"apiVersion": "v1", "kind": "List", "items": objs}))

    def get(self, resource, name, *, missing=False):
        args = ["get", resource, name, "-o", "json"]
        if missing:
            args.append("--ignore-not-found")
        result = self.k(*args).stdout
        obj = json.loads(result) if result.strip() else None
        if resource == "iacstack" and obj is not None:
            run = obj.get("status", {}).get("execution", {})
            op = run.get("intent", {}).get("operation")
            phase = run.get("phase")
            approval = run.get("approvalState")
            signature = (op, phase, approval)
            if op in ("apply", "destroy") and signature != self.reported_phase.get(name):
                self.reported_phase[name] = signature
                safe_phase = phase if phase in RUN_PHASES else "other"
                safe_approval = approval if approval in ("Pending", "Approved", "Rejected", "Expired") else "none"
                progress(f"operation={op} phase={safe_phase} approval={safe_approval}")
        return obj

    def bind(self, name, subjects, rules):
        self.apply(
            body("Role", name, self.ns, "rbac.authorization.k8s.io/v1", rules=rules),
            body("RoleBinding", name, self.ns, "rbac.authorization.k8s.io/v1",
                 roleRef=dict(apiGroup="rbac.authorization.k8s.io", kind="Role", name=name),
                 subjects=[dict(kind="ServiceAccount", namespace=self.ns, name=sa) for sa in subjects]),
        )

    def recover_failed_probe(self, attempt):
        """Explicit retry of teardown for a failed identity probe, before any engine was installed."""
        require(self.suite == "tekton-native" and re.fullmatch(r"[0-9]{8,20}-1", attempt)
                and attempt + "-" + self.engine != self.run_id and self.cluster == "iacstack-e2e-" + self.session,
                "Invalid prior setup attempt")
        ns = "iacstack-e2e-" + attempt + "-" + self.engine
        def associations():
            return json.loads(self.a("eks", "list-pod-identity-associations", "--cluster-name",
                                     self.cluster, "--namespace", ns).stdout)["associations"]

        links = associations()
        require(len(links) == 1, "Prior runner association missing or ambiguous")
        key = links[0]["associationId"]
        args = ("--cluster-name", self.cluster, "--association-id", key)
        link = json.loads(self.a("eks", "describe-pod-identity-association", *args).stdout)["association"]
        require(link["clusterName"] == self.cluster and link["namespace"] == ns and
                link["associationId"] == key and link["serviceAccount"] == self.sa and
                link["roleArn"] == self.role, "Prior runner binding mismatch")
        pods = json.loads(command("kubectl", "-n", ns, "get", "pods", "-o", "json").stdout)["items"]
        require(len(pods) == 1 and pods[0]["metadata"]["namespace"] == ns and
                pods[0]["metadata"]["name"] == "assert-pod-identity" and
                pods[0]["spec"]["serviceAccountName"] == self.sa and
                pods[0]["status"]["phase"] == "Failed", "Not an isolated failed probe")
        require(not command("kubectl", "get", "crd", "pipelineruns.tekton.dev", "iacstacks.iacstack.io",
                            "workflows.argoproj.io", "--ignore-not-found", "-o", "name").stdout.strip(),
                "Refusing probe-only cleanup with installed engines")
        command("kubectl", "delete", "namespace", ns, "--wait=true", "--timeout=90s", timeout=105)
        self.a("eks", "delete-pod-identity-association", *args)
        wait(lambda: not associations(), "Prior association still present", 60)
        require(not command("kubectl", "get", "namespace", ns, "--ignore-not-found", "-o", "name").stdout.strip(),
                "Prior namespace still present")
        progress("probe_cleanup=ABSENT")

    def setup(self):
        account = json.loads(self.a("sts", "get-caller-identity").stdout)
        require(account["Account"] == self.account, "Caller is outside lab account")
        cluster = json.loads(self.a("eks", "describe-cluster", "--name", self.cluster).stdout)["cluster"]
        require(cluster["status"] == "ACTIVE" and cluster["resourcesVpcConfig"]["vpcId"] == self.vpc, "Wrong EKS session")
        require(self.k("config", "view", "--minify", "-o", "jsonpath={.clusters[0].cluster.server}").stdout
                == cluster["endpoint"], "kubeconfig does not target this EKS session")
        if os.getenv("EKS_EVIDENCE_RUN"):
            self.recover_failed_probe(os.environ["EKS_EVIDENCE_RUN"])
        self.k("create", "namespace", self.ns)
        self.namespace_created = True
        for sa in (self.sa, "reader", "reviewer", "outsider"):
            self.k("create", "serviceaccount", sa)
        self.association = json.loads(self.a(
            "eks", "create-pod-identity-association", "--cluster-name", self.cluster, "--namespace",
            self.ns, "--service-account", self.sa, "--role-arn", self.role).stdout)["association"]["associationId"]
        if self.suite == "tekton-native":
            from rfc.infra import Infra
            # Let the association propagate before admission of the first Pod.
            # Both STS identity and all scoped read checks remain mandatory.
            time.sleep(15)
            self.identity()
            self.extension = Infra(self)
            self.extension.setup()
            return
        self.bind("runner", [self.sa], [
            dict(apiGroups=["argoproj.io"], resources=["workflowtaskresults"], verbs=["create", "patch"]),
            dict(apiGroups=[""], resources=["configmaps"], verbs=["get", "list", "watch", "create", "patch",
                                                                "update", "delete"]),
        ])
        self.bind("review", ["reader", "reviewer"], [
            dict(apiGroups=["argoproj.io"], resources=["workflows"], verbs=["get"]),
            dict(apiGroups=[""], resources=["configmaps"], resourceNames=["lab-artifacts"], verbs=["get"]),
        ])
        self.bind("terminal-discovery", ["reviewer"], [
            dict(apiGroups=["iacstack.io"], resources=["iacstacks"], verbs=["get", "list"]),
            dict(apiGroups=[""], resources=["pods"], verbs=["get", "list"]),
            dict(apiGroups=[""], resources=["pods/log"], verbs=["get"]),
        ])
        self.bind("decision", ["reviewer"], [
            dict(apiGroups=["iacstack.io"], resources=["iacstackapprovals"], verbs=["create"]),
        ])
        self.apply(configmap("lab-artifacts", self.ns, {
            "s3": yaml.safe_dump({"archiveLogs": False, "s3": {
                "bucket": self.bucket, "region": self.region, "useSDKCreds": True,
                "endpoint": f"s3.{self.region}.amazonaws.com",
                "keyFormat": f"{self.prefix}/artifacts/{self.run_id}/{{{{workflow.name}}}}/{{{{pod.name}}}}",
            }})
        }))
        docs = list(yaml.safe_load_all(self.k("kustomize", str(BASE)).stdout))
        self.configs = {}
        for obj in docs:
            if obj["kind"] != "ConfigMap":
                continue
            prefix = obj["metadata"]["name"].rsplit("-", 1)[0]
            self.configs[prefix] = obj["metadata"]["name"]
            obj["metadata"]["namespace"] = self.ns
            if prefix == "iacstack-compose-settings":
                obj["data"].update(IAC_ENGINE=self.engine, IACSTACK_BACKEND="s3", IACSTACK_S3_BUCKET=self.bucket,
                                   IACSTACK_S3_REGION=self.region, IACSTACK_S3_PREFIX=self.s3prefix)
            if prefix == "iacstack-compose-scripts":
                # Run the pinned product approval publisher on the original
                # EKS fixture. The source module remains at the harness SHA.
                approval = Path(os.environ["EKS_CANDIDATE_DIR"]) / "examples/composable-pipeline/scripts/approval-request.sh"
                obj["data"]["approval-request.sh"] = approval.read_text()
                if self.suite in ("rfc", "impact"):
                    marker = "iacstack result --outcome Verified"
                    require(obj["data"]["apply.sh"].count(marker) == 1, "Apply publisher changed")
                    obj["data"]["apply.sh"] = obj["data"]["apply.sh"].replace(marker, """
if [[ "$stack" == compose-producer ]]; then
  live=$(kubectl -n "$IACSTACK_E2E_NAMESPACE" get configmap "$stack" -o json | jq -er '.data.message')
  [[ "$live" == "$TF_VAR_message" ]]
  iacstack result --outcome Verified --outputs-sha256 "$(printf %s "$live" | sha256sum | cut -d' ' -f1)"
else
  iacstack result --outcome Verified
fi
""")
                if self.policy_gate_image:
                    obj["data"]["plan.sh"] = add_plan_export(obj["data"]["plan.sh"])
                backend = obj["data"]["backend.sh"]
                marker = '"-backend-config=key=$state_key"'
                require(backend.count(marker) == 1, "Backend configuration drift")
                obj["data"]["backend.sh"] = backend.replace(
                    marker, marker + ' "-backend-config=workspace_key_prefix=$IACSTACK_S3_PREFIX/workspaces"')
                helper = obj["data"]["execution-context.sh"]
                allow = f'[[ "$module" == {KIND_MODULE} ]]'
                require(helper.count(allow) == 1, "Fixture source allowlist drift")
                obj["data"]["execution-context.sh"] = helper.replace(
                    allow, f'[[ "$module" == {KIND_MODULE} || "$module" == {AWS_MODULE} || "$module" == {INTERRUPTION_MODULE} ]]')
                # Forward one graceful interrupt to the active engine so this
                # fixture tests controlled Pod termination, not state surgery.
                apply_script = obj["data"]["apply.sh"]
                apply_line = '"$IAC_ENGINE" apply -input=false "$plan"\n'
                require(apply_script.count(apply_line) == 1, "Fixture Apply hook drift")
                hook = Path(INTERRUPTION_MODULE, "forward.sh").read_text()
                obj["data"]["apply.sh"] = apply_script.replace(apply_line, hook)
                # Only the fixture's disposable copy is changed. Each test namespace
                # can now run the actual reference provider without touching kind.
                validate = obj["data"]["validate.sh"]
                marker = 'prepare_module\n'
                require(validate.count(marker) == 1, "Fixture validation hook drift")
                obj["data"]["validate.sh"] = validate.replace(marker, marker +
                    'if [[ "$module" == ' + KIND_MODULE + ' ]]; then\n'
                    '  sed -i "s/iacstack-quickstart/$IACSTACK_E2E_NAMESPACE/g" "$work_module_dir/main.tf"\n'
                    'fi\n')
            self.apply(obj)
        self.templates = {x["metadata"]["name"]: x for x in docs if x["kind"] == "WorkflowTemplate"}
        self.templates["iacstack-compose-adoption"] = yaml.safe_load(
            Path("tests/eks/adoption/workflow.yaml").read_text())
        for variant, base in (("direct", "direct"), ("manual", "manual"), ("opa", "opa"), ("checkov", "checkov"),
                              ("combined", "combined"), ("expires", "manual"), ("aws", "manual"), ("adoption", "manual"),
                              ("terminal", "manual")):
            self.workflow_template(variant, base)
        if self.policy_gate_image:
            self.apply(configmap(POLICY_GATE_CONFIGMAP, self.ns, {
                name: (POLICY_GATE_FIXTURE / name).read_text() for name in POLICY_GATE_FILES
            }))
            for template, (base, _) in POLICY_GATE_VARIANTS.items():
                self.workflow_template(template, base)
        values = yaml.safe_load((BASE / "controller-values.yaml").read_text())
        original = {x["name"]: x for x in values["workflows"]}
        values["controller"]["stackNamespace"] = self.ns
        values["image"] = dict(zip(("repository", "digest"), self.images["controller"].split("@")))
        values["workflows"] = []
        aliases = [(key, key) for key in NAMES] + [
            ("expires", "manual"), ("aws", "manual"), ("adoption", "manual"), ("terminal", "manual")
        ]
        if self.policy_gate_image:
            aliases.extend((template, base) for template, (base, _) in POLICY_GATE_VARIANTS.items())
        for template, base in aliases:
            alias = dict(original[f"compose-{base}"])
            alias.update(name=f"compose-{template}", namespace=self.ns, serviceAccountName=self.sa,
                         templateRef={"name": f"iacstack-compose-{template}"})
            if template == "aws":
                alias.pop("namespace", None)
                alias["namespaceMode"] = "stack"
            if template == "terminal":
                alias["contract"] = dict(alias["contract"], reviewDigest=True)
            values["workflows"].append(alias)
        if os.environ.get("EKS_QUALIFICATION_PROFILE") == "v050" and self.suite in ("full", "operations", "observability", "day2"):
            from v050.profile import Qualification
            self.qualification = Qualification(self)
            self.qualification.configure(values)
        if self.suite in {"rfc", "impact", "window"}:
            from rfc.matrix import Matrix
            self.extension = Matrix(self, values)
            self.identity()
            self.extension.setup()
            return
        dest = self.output / "suite-values.yaml"
        dest.write_text(yaml.safe_dump(values))
        self.release = True
        command("helm", "upgrade", "--install", "iacstack-controller", str(Path(os.environ["EKS_CANDIDATE_DIR"]) / "charts/iacstack-controller"),
                "-n", self.ns, "-f", str(dest), "--wait", "--timeout", "5m", timeout=340)
        self.identity()
        if self.suite == "tekton":
            from rfc.tekton import Experimental
            self.extension = Experimental(self, values)
            self.extension.setup()

    def workflow_template(self, variant, base, *, apply=True):
        raw = self.templates[f"iacstack-compose-{'adoption' if variant == 'adoption' else base}"]
        obj = json.loads(json.dumps(raw))
        obj["metadata"].update(name=f"iacstack-compose-{variant}", namespace=self.ns)
        spec = obj["spec"]
        spec["serviceAccountName"] = self.sa
        for volume in spec["volumes"]:
            if cm := volume.get("configMap"):
                if not cm["name"].startswith(tuple(x + "-" for x in self.configs)):
                    cm["name"] = self.configs[cm["name"]]
        parameters = {p["name"]: p for p in spec["arguments"]["parameters"]}
        parameters["runner-image"]["value"] = self.images[self.engine]
        templates = {t["name"]: t for t in spec["templates"]}
        for template in templates.values():
            container = template.get("container", {})
            for envfrom in container.get("envFrom", []):
                cm = envfrom.get("configMapRef", {})
                cm["name"] = self.configs.get(cm["name"], cm["name"])
            if "envFrom" in container:
                container.setdefault("env", []).extend({"name": k, "value": v} for k, v in {
                    "AWS_REGION": self.region, "AWS_EC2_METADATA_DISABLED": "true",
                    "IACSTACK_E2E_NAMESPACE": self.ns,
                    "TF_VAR_e2e_namespace": self.ns,
                    "TF_VAR_vpc_id": self.vpc, "TF_VAR_test_run": self.run_id, "TF_VAR_lab_session": self.session,
                }.items())
        plan = templates["plan"]

        def artifact(name, path, flag):
            next(e for e in plan["container"]["env"] if e["name"] == flag)["value"] = "true"
            plan["outputs"].setdefault("artifacts", []).append({"name": name, "path": path, "archive": {"none": {}}})
            spec["artifactRepositoryRef"] = {"configMap": "lab-artifacts", "key": "s3"}

        if "approval-mode" in parameters:
            parameters["approval-mode"]["value"] = "managed"
            parameters["approval-ttl"]["value"] = "25s" if variant == "expires" else "20m"
            parameters["require-chg"]["value"] = "true"
            gate = templates["approval"]
            gate["inputs"]["parameters"].append({"name": "chg", "default": ""})
            gate["outputs"]["parameters"].append({"name": "chg", "valueFrom": {"supplied": {}, "default": ""}})
            artifact("plan-review-text", "/tmp/plan.txt", "PUBLISH_REVIEW")
        if variant == "manual":
            artifact("plan-review", "/tmp/plan.html", "REPORT_ENABLED")
        if variant == "terminal":
            # Publish two named, synthetic outputs from a user-defined step;
            # neither the step nor the names need built-in CLI knowledge.
            flow = templates["pipeline"]["steps"]
            review = [i for i, group in enumerate(flow) if any(item["name"] == "review" for item in group)]
            require(len(review) == 1, "Could not place terminal review fixture before gate")
            flow.insert(review[0], [{"name": "team-check", "template": "team-check"}])
            spec["templates"].append({
                "name": "team-check", "activeDeadlineSeconds": 60,
                "container": {"image": self.images[self.engine], "command": ["/bin/sh", "-ec"],
                              "args": ["echo custom-step-log; echo custom-report-body > /tmp/team-report; "
                                       "echo custom-notes-body > /tmp/team-notes"]},
                "outputs": {"artifacts": [{"name": name, "path": path, "archive": {"none": {}}}
                                          for name, path in (("team-report", "/tmp/team-report"),
                                                             ("team-notes", "/tmp/team-notes"))]},
            })
        if variant in POLICY_GATE_VARIANTS:
            require(self.policy_gate_image, "Missing pinned Policy Gate image")
            configure_policy_gate(obj, POLICY_GATE_VARIANTS[variant][1], self.policy_gate_image,
                                  invalid=variant == "pg-invalid")
        # The EKS runner uses private S3 artifacts across stages, not a shared volume.
        from workspace_s3 import convert
        convert(obj, self.bucket, self.region, self.prefix)
        if variant == "terminal":
            from rfc.matrix import digest_transport
            digest_transport(templates)
        if self.suite in ("rfc", "window", "impact"):
            for item in templates.values():
                if "env" in item.get("container", {}) and item["name"] != "approval-request":
                    item["container"]["env"].append({"name":"IACSTACK_WORKFLOW_UID", "value":"{{workflow.uid}}"})
        if apply:
            self.apply(obj)
        return obj

    def identity(self):
        # No IMDS fallback: confirm the actual ServiceAccount obtained its configured role.
        pod = body("Pod", "assert-pod-identity", self.ns, spec={
            "restartPolicy": "Never", "serviceAccountName": self.sa, "containers": [{
                "name": "aws", "image": self.images[self.engine],
                "command": ["aws", "sts", "get-caller-identity", "--output", "json"],
                "env": [{"name": "AWS_EC2_METADATA_DISABLED", "value": "true"}],
            }, {
                "name": "permissions", "image": self.images[self.engine],
                "command": ["bash", "-c", RUNNER_PREFLIGHT],
                "env": [{"name": k, "value": v} for k, v in {
                    "AWS_EC2_METADATA_DISABLED": "true", "AWS_REGION": self.region,
                    "AWS_DEFAULT_REGION": self.region, "AWS_MAX_ATTEMPTS": "3",
                    "LAB_VPC": self.vpc, "LAB_BUCKET": self.bucket, "LAB_ACCOUNT": self.account,
                }.items()],
            }],
        })
        self.apply(pod)

        def finished():
            phase = self.get("pod", "assert-pod-identity")["status"].get("phase")
            return phase if phase in ("Failed", "Succeeded") else None

        phase = wait(finished, "Pod Identity preflight did not finish", 180)
        probes = self.k("logs", "assert-pod-identity", "-c", "permissions", check=False)
        print(probes.stdout + probes.stderr)
        for probe in ("ec2:DescribeVpcs", "ec2:DescribeSecurityGroups", "ec2:DescribeNetworkInterfaces",
                      "s3:GetBucketLocation"):
            if "runner-read " + probe + " FAIL" in probes.stdout.splitlines():
                progress("identity_probe_failed=" + probe)
        require(phase == "Succeeded" and probes.returncode == 0, "Pod Identity AWS read preflight failed")
        actual = json.loads(self.k("logs", "assert-pod-identity", "-c", "aws").stdout)
        role_name = self.role.rsplit("/", 1)[-1]
        require(actual["Account"] == self.account and
                actual["Arn"].startswith(f"arn:aws:sts::{self.account}:assumed-role/{role_name}/"),
                "Plan runner ServiceAccount did not use the dedicated Pod Identity role")

    def active(self, name):
        return self.get("iacstack", name).get("status", {}).get("execution", {})

    def new(self, name, recipe, message="reference-configuration", *, aws=False, drift=None, module=None,
            depends=None, destroy_on_delete=False):
        self.bind("claim-" + name, [self.sa], [
            dict(apiGroups=["iacstack.io"], resources=["iacstacks"], resourceNames=[name], verbs=["get"]),
            *([] if self.extension else [dict(apiGroups=["iacstack.io"], resources=["iacstacks/status"], resourceNames=[name], verbs=["patch"])]),
        ])
        self.apply(body("IaCStack", name, self.ns, "iacstack.io/v1alpha1", spec={
            "sourceRef": {"repository": "https://github.com/iacstack/iac-stack-controller.git",
                          "version": self.sha, "path": module or (AWS_MODULE if aws else KIND_MODULE)},
            "workflowRef": {"name": "compose-" + recipe}, "inputs": {"message": message},
            "lifecycle": {"deletionPolicy": "Destroy" if destroy_on_delete else "Retain"},
            **({"reconciliation": {"driftCheckInterval": drift}} if drift else {}),
            **({"dependsOn": [{"name": depends, "checkOnOutputChange": True}]} if depends else {}),
        }))
        self.names.append(name)

    def patch(self, name, **spec):
        self.k("patch", "iacstack", name, "--type=merge", "-p", json.dumps({"spec": spec}))

    def cm(self, name):
        return self.get("configmap", name, missing=True)

    def done(self, name, expected="Ready", after=0):
        def ready():
            run = self.active(name)
            if not run.get("finishedAt") or run.get("sequence", 0) <= after:
                return None
            require(run.get("result") == expected, f"{name}: expected {expected}; received {run}")
            return run
        return wait(ready, f"Terminal stack {name}")

    def gate(self, name, *, after=0):
        def available():
            run = self.active(name)
            if run.get("sequence", 0) <= after:
                return None
            if run.get("approvalState") == "Pending" and run.get("approval", {}).get("pending"):
                return run
            require(not (run.get("finishedAt") or run.get("observationEndedAt")), f"{name}: reached terminal state before managed gate: {run}")
        return wait(available, f"Managed gate {name}")

    def edit_pending_drift(self, name, gate):
        # The timer has already fired. Neither an operational edit nor disabling
        # future checks may invalidate this reviewed, unclaimed attempt.
        stack = self.get("iacstack", name)
        require(gate["trigger"] == "DriftCheck" and stack["spec"]["reconciliation"]["driftCheckInterval"],
                "Expected an interval-triggered review")
        for update in ({"retryPolicy": {"strategy": "None"}}, {"driftCheckInterval": None}):
            generation = stack["metadata"]["generation"]
            uid = stack["metadata"]["uid"]
            # Compare UID/generation in the same write, never patch status.
            key, value = next(iter(update.items()))
            self.k("patch", "iacstack", name, "--type=json", "-p", json.dumps([
                {"op": "test", "path": "/metadata/uid", "value": uid},
                {"op": "test", "path": "/metadata/generation", "value": generation},
                ({"op": "remove", "path": "/spec/reconciliation/driftCheckInterval"} if value is None else
                 {"op": "add", "path": "/spec/reconciliation/retryPolicy", "value": value}),
            ]))

            def observed():
                current = self.get("iacstack", name)
                meta, status = current["metadata"], current["status"]
                require(meta["uid"] == uid and meta["generation"] == generation + 1,
                        "Unexpected concurrent stack edit")
                if status.get("observedGeneration") != meta["generation"]:
                    return None
                rec = current["spec"]["reconciliation"]
                require((key not in rec if value is None else rec[key]["strategy"] == "None"),
                        "Operational edit not stored")
                assert_same_drift_review(gate, status)
                return current

            stack = wait(observed, "Controller did not observe the operational edit", 90)

    def destroy_gate(self, name, stable):
        # Set Destroy at creation. A later spec patch can launch an Apply between
        # the verified revision and deletion. Never approve that intermediate run.
        require(name in self.names, "Not a stack created by this suite")
        stack = self.get("iacstack", name)
        meta = stack["metadata"]
        uid = meta["uid"]
        current = stack.get("status", {}).get("execution", {})
        intent = current.get("intent", {})
        require(not meta.get("deletionTimestamp") and
                stack["spec"].get("lifecycle", {}).get("deletionPolicy") == "Destroy" and
                current.get("sequence") == stable["sequence"] and current.get("workflowUID") and
                current["workflowUID"] == stable["workflowUID"] and
                current.get("closure") == "Confirmed" and current.get("finishedAt") and
                current.get("reason") == "Verified" and current.get("result") == "Ready" and
                intent.get("operation") == "apply" and intent.get("uid") == uid and
                intent.get("generation") == meta["generation"],
                "Refusing delete without the current verified Apply")
        self.k("delete", "iacstack", name, "--wait=false")
        pending = self.gate(name, after=stable["sequence"])
        target = pending.get("intent", {})
        require(target.get("operation") == "destroy" and target.get("deleting") is True and
                target.get("uid") == uid and pending.get("workflowUID") and
                pending["workflowUID"] != stable["workflowUID"] and
                pending["approval"].get("workflowUID") == pending["workflowUID"],
                "Refusing approval without a new matching Destroy")
        return pending

    def submit(self, name, run, decision="Approve", *, who="reviewer", fields=None, plan=None, check=True):
        gate = run["approval"]
        native = self.suite == "tekton-native"
        if native and decision == "Approve" and not plan and self.active(name).get("workflowUID") == run["workflowUID"]:
            self.extension.review(name, run)
        return self.k(f"--as=system:serviceaccount:{self.ns}:{who}", "create", "-f", "-", data=json.dumps(body(
            "IaCStackApproval", gate["recordName"], self.ns, "iacstack.io/v1alpha1", spec={
                "stack": name, "stackUID": self.get("iacstack", name)["metadata"]["uid"],
                "workflowUID": gate["workflowUID"], "nodeID": gate["nodeID"], "planID": plan or gate["planID"],
                **({"reviewDigest": gate["preview"]["sha256"]} if native and decision == "Approve" else {}),
                "decision": decision, "fields": fields if fields is not None else {} if native and name != "compose-guards" else
                ({"chg": "CHG042"} if decision == "Approve" else {}),
            })), check=check)

    def state(self, name):
        key = f"{self.s3prefix}/{name}/terraform.tfstate"
        head = json.loads(self.a("s3api", "head-object", "--bucket", self.bucket, "--key", key).stdout)
        require(head.get("ServerSideEncryption") and head.get("VersionId") not in ("null", None, ""),
                "State is not encrypted and versioned")
        return head["VersionId"]

    def state_absent(self, name):
        result = json.loads(self.a("s3api", "list-objects-v2", "--bucket", self.bucket,
                                 "--prefix", f"{self.s3prefix}/{name}/").stdout)
        require(not result.get("Contents"), "A denied or interrupted workflow wrote state")

    def state_lock(self, name):
        key = f"{self.s3prefix}/{name}/terraform.tfstate.tflock"
        result = json.loads(self.a("s3api", "list-objects-v2", "--bucket", self.bucket, "--prefix", key).stdout)
        return any(o["Key"] == key for o in result.get("Contents", []))

    def no_lock(self, name):
        require(not self.state_lock(name), "State lock leaked")

    def workflow(self, run):
        return self.get("workflow", run["workflow"])

    def assert_cm(self, name, message="reference-configuration"):
        require((self.cm(name) or {}).get("data", {}).get("message") == message, f"{name}: unexpected live resource")

    def delete_plan_pod(self, run):
        gate = run["approval"]
        pods = json.loads(self.k("get", "pods", "-l", f"workflows.argoproj.io/workflow={gate['workflow']}",
                                 "-o", "json").stdout)["items"]
        matches = [p["metadata"]["name"] for p in pods if
                   p["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-id") == gate["artifactNodeID"]]
        require(len(matches) == 1, "Exact Plan pod could not be located")
        self.k("delete", "pod", matches[0], "--wait=true", "--timeout=60s")
        require(not self.get("pod", matches[0], missing=True), "Plan pod still exists")

    def fetch_review(self, run, html=False, *, remove_plan=False, authorized=True, binary=False):
        gate = run["approval"]
        if remove_plan:
            self.delete_plan_pod(run)
        artifact = "planned" if binary else ("plan-review" if html else gate["artifact"])
        user = "reader" if authorized or binary else "outsider"
        token = self.k("create", "token", user, "--duration=10m").stdout.strip()
        with self.argo_forward() as url:
            endpoint = (f"{url}/artifact-files/{self.ns}/workflows/"
                        f"{gate['workflow']}/{gate['artifactNodeID']}/outputs/{artifact}")
            # TLS termination in this private test is localhost-only via authenticated kubeconfig.
            # Log only HTTP code and the fixed probe case, never response bodies or tokens.
            result = command("curl", "-kfsS", "--max-time", "30", "--write-out",
                             "%{stderr}\niacstack_http=%{response_code}\n", "-H", "@-", endpoint,
                             data=f"Authorization: Bearer {token}\n", check=False)
            probe = "binary-denied" if binary else ("html-reader" if html else
                                                     ("text-reader" if authorized else "text-outsider"))
            http = artifact_http_status(result.stderr)
            progress(f"artifact_probe={probe} http={http} curl_exit={result.returncode}")
            if authorized:
                require(result.returncode == 0, f"Review artifact request failed: {probe} HTTP {http}")
            if authorized:
                require(("<html" in result.stdout.lower() or "<!doctype html" in result.stdout.lower()) if html
                        else "kubernetes_config_map_v1.example" in result.stdout, "Unexpected plan evidence")
            else:
                # An authorized reviewer must not be able to download the binary workspace.
                # The Argo server can surface storage-level IAM denial as HTTP 5xx.
                expected = {"401", "403", "500"} if binary else {"401", "403"}
                if not binary and http == "500" and result.returncode == 22:
                    # A generic 500 is not a denial. Verify independent Kubernetes RBAC
                    # and an Argo log entry naming the same actor and live Workflow.
                    identity = f"system:serviceaccount:{self.ns}:outsider"
                    access = self.k(f"--as={identity}", "--as-group=system:authenticated",
                                    "--as-group=system:serviceaccounts",
                                    f"--as-group=system:serviceaccounts:{self.ns}",
                                    "auth", "can-i", "get", f"workflows.argoproj.io/{gate['workflow']}",
                                    check=False)
                    require(access.stdout.strip() == "no", "Outsider was not denied Workflow get by Kubernetes RBAC")
                    logs = command("kubectl", "-n", "argo-workflows", "logs",
                                   "deployment/argo-workflows-server", "--since=2m", "--tail=200")
                    require(argo_logged_workflow_rbac_denial(logs.stdout, gate["workflow"], self.ns),
                            "Argo HTTP 500 was not backed by an exact Workflow RBAC denial")
                    progress("artifact_probe=text-outsider status=RBAC_DENIED_CONFIRMED")
                else:
                    require(result.returncode == 22 and http in expected,
                            f"Unexpected result for excluded artifact: {probe} HTTP {http}")

    @contextmanager
    def argo_forward(self):
        forward = subprocess.Popen(["kubectl", "-n", "argo-workflows", "port-forward", "--address=127.0.0.1",
                                    "service/argo-workflows-server", ":2746"], text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            require(select.select([forward.stdout], [], [], 20)[0], "Argo port-forward timed out")
            listen = re.search(r"127\.0\.0\.1:(\d+)", forward.stdout.readline())
            require(listen, "Argo port-forward failed")
            yield f"https://127.0.0.1:{listen[1]}"
        finally:
            forward.terminate()
            forward.wait(timeout=20)

    def pipeline(self, recipe):
        name = f"compose-{recipe}"
        message = "review-me" if recipe == "opa" else "reference-configuration"
        self.new(name, recipe, message)
        if recipe in ("manual", "opa"):
            run = self.gate(name)
            require(not self.cm(name), "Review gate allowed changes before approval")
            if recipe == "manual":
                self.fetch_review(run, remove_plan=True)
                self.fetch_review(run, html=True)
                self.fetch_review(run, authorized=False)
                self.fetch_review(run, authorized=False, binary=True)
            self.submit(name, run)
        run = self.done(name)
        self.assert_cm(name, message)
        self.state(name)
        self.no_lock(name)
        if recipe in ("direct", "checkov", "combined"):
            require(not run.get("approval"), "Unnecessary human gate")
            nodes = self.workflow(run).get("status", {}).get("nodes", {})
            plan = next(n for n in nodes.values() if n.get("displayName") == "plan")
            require(not any(a["name"] == "plan-review" for a in plan.get("outputs", {}).get("artifacts", [])),
                    "Disabled HTML was published")
        if recipe == "combined":
            self.patch(name, inputs={"message": "deny-me"})
            self.done(name, "ReconcileBlocked", after=run["sequence"])
            self.assert_cm(name, message)

    def policy_gate(self):
        automatic, reviewed, rejected, denied, invalid, combined = POLICY_GATE_STACK_NAMES

        def no_apply(name, run, *, node_failed=False):
            self.state_absent(name)
            self.no_lock(name)
            require(not self.cm(name), "Policy Gate path mutated the workload")
            nodes = self.workflow(run).get("status", {}).get("nodes", {}).values()
            require(not any(n.get("templateName") == "apply" and n.get("phase") not in ("Skipped", "Omitted")
                            for n in nodes), "Blocked Policy Gate path started Apply")
            if node_failed:
                require(any(n.get("templateName") == "opa" and n.get("phase") in ("Failed", "Error")
                            for n in nodes), "Failure did not occur in Policy Gate evaluation")

        self.new(automatic, "pg-uat", destroy_on_delete=True)
        stable = self.done(automatic)
        require(not stable.get("approval"), "Policy Gate Allow opened a human gate")
        self.assert_cm(automatic)
        version = self.state(automatic)
        self.no_lock(automatic)

        self.new(reviewed, "pg-production")
        pending = self.gate(reviewed)
        no_apply(reviewed, pending)
        wrong = "0" * 64 if pending["approval"]["planID"] != "0" * 64 else "1" * 64
        self.submit(reviewed, pending, plan=wrong)
        wait(lambda: self.active(reviewed).get("approvalState") == "InvalidDecision", "Wrong plan not rejected")
        no_apply(reviewed, pending)
        self.k("delete", "iacstackapproval", pending["approval"]["recordName"])
        self.submit(reviewed, pending)
        self.done(reviewed)
        self.assert_cm(reviewed)
        self.state(reviewed)
        self.no_lock(reviewed)

        self.new(rejected, "pg-uat", "review-me")
        pending = self.gate(rejected)
        self.submit(rejected, pending, "Reject")
        no_apply(rejected, self.done(rejected, "ReconcileBlocked"))

        self.new(denied, "pg-uat", "deny-me")
        denied_run = self.done(denied, "ReconcileBlocked")
        require(not denied_run.get("approval"), "Policy Gate Deny opened a human gate")
        no_apply(denied, denied_run)

        self.new(invalid, "pg-invalid")
        no_apply(invalid, self.done(invalid, "Failed"), node_failed=True)

        # Reuse the existing Combined chain too: Checkov and Policy Gate
        # both run on the same saved plan path, with no additional OPA gate.
        self.new(combined, "pg-combined")
        accepted = self.done(combined)
        self.assert_cm(combined)
        combined_version = self.state(combined)

        def combined_outcomes(run, expected):
            nodes = self.workflow(run).get("status", {}).get("nodes", {}).values()
            observed = {n["templateName"]: (n.get("outputs", {}).get("result") or "").strip()
                        for n in nodes if n.get("templateName") in ("checkov", "opa") and n.get("phase") == "Succeeded"}
            require(observed == {"checkov": "Pass", "opa": expected},
                    "Combined workflow did not prove both scanner and Policy Gate outcomes")

        combined_outcomes(accepted, "AutoApply")
        self.patch(combined, inputs={"message": "deny-me"})
        blocked = self.done(combined, "ReconcileBlocked", after=accepted["sequence"])
        combined_outcomes(blocked, "Deny")
        require(not blocked.get("approval"), "Combined Deny opened a human gate")
        self.assert_cm(combined)
        require(self.state(combined) == combined_version, "Policy Gate Deny changed a pre-existing state")
        self.no_lock(combined)

        # Exercise real operation context. Only destroy this test's own ConfigMap.
        pending = self.destroy_gate(automatic, stable)
        require(self.cm(automatic) and self.state(automatic) == version,
                "Destroy took effect before approval")
        self.submit(automatic, pending)
        wait(lambda: self.get("iacstack", automatic, missing=True) is None, "Policy Gate destroy did not finish")
        require(not self.cm(automatic), "Approved destroy did not remove the fixture")
        self.no_lock(automatic)

    def approval_guards(self):
        name = "compose-guards"
        native = self.suite == "tekton-native"
        self.new(name, "guards" if native else "manual")
        run = self.gate(name)
        denied = self.submit(name, run, who="reader", check=False)
        require(denied.returncode and "Forbidden" in denied.stderr, "Reader could submit approval")
        can_patch = self.k(f"--as=system:serviceaccount:{self.ns}:reviewer", "auth", "can-i", "patch",
                           "pipelineruns.tekton.dev" if native else "workflows.argoproj.io", check=False)
        require(can_patch.stdout.strip() == "no", "Reviewer can edit native execution")
        wrong = "0" * 64 if run["approval"]["planID"] != "0" * 64 else "1" * 64
        self.submit(name, run, plan=wrong)
        wait(lambda: self.active(name).get("approvalState") == "InvalidDecision", "Wrong plan not rejected")
        self.state_absent(name)
        self.k("delete", "iacstackapproval", run["approval"]["recordName"])
        self.submit(name, run, fields={})
        wait(lambda: self.active(name).get("approvalState") == "InvalidDecision", "Missing CHG not rejected")
        self.state_absent(name)
        self.k("delete", "iacstackapproval", run["approval"]["recordName"])
        self.submit(name, run, "Reject")
        self.done(name, "ReconcileBlocked")
        self.state_absent(name)
        require(not self.cm(name), "Rejected plan changed the target")
        if native:
            return  # Native expiration has its own CustomRun case.
        expires = "compose-expires"
        self.new(expires, "expires")
        old = self.gate(expires)
        self.done(expires, "ReconcileBlocked")
        self.submit(expires, old)
        self.state_absent(expires)
        require(not self.cm(expires), "Expired plan changed the target")

    def drift_and_isolation(self):
        first, second = "compose-parallel-a", "compose-parallel-b"
        self.new(first, "direct", drift="45s")
        self.new(second, "direct")
        self.done(second)
        old = self.done(first)
        version = self.state(second)
        cm = self.cm(first)
        self.k("patch", "cm", first, "--type=merge", "-p", '{"data":{"message":"manual-drift"}}')
        self.assert_cm(first, "manual-drift")
        # No spec change: the controller must enqueue its next drift check.
        rerun = self.done(first, after=old["sequence"])
        require(rerun.get("trigger") == "DriftCheck", "Scheduled reconciliation was not classified as drift check")
        self.assert_cm(first)
        require(self.cm(first)["metadata"]["uid"] == cm["metadata"]["uid"], "Drift repair recreated the target")
        self.assert_cm(second)
        require(self.state(second) == version, "Stack modified another stack's state")
        self.no_lock(first)
        self.no_lock(second)

    def interruption(self):
        name = "compose-interrupted"
        self.new(name, "manual")
        initial = self.gate(name)
        self.submit(name, initial)
        stable = self.done(name)
        state = self.state(name)
        self.patch(name, inputs={"message": "second-revision"})
        pending = self.gate(name, after=stable["sequence"])
        self.k("rollout", "restart", "deployment/iacstack-controller")
        self.k("rollout", "status", "deployment/iacstack-controller", "--timeout=180s", timeout=200)
        resumed = self.active(name)
        require(resumed.get("approval", {}).get("workflowUID") == pending["approval"]["workflowUID"] and
                resumed.get("approval", {}).get("planID") == pending["approval"]["planID"],
                "Controller restarted with a different review target")
        self.k("delete", "pipelinerun" if self.suite=="tekton-native" else "workflow", pending["workflow"], "--cascade=foreground", "--timeout=150s", timeout=170)
        lost = wait(lambda: (r := self.active(name)).get("reason") == "ExecutionMissing" and r,
                    "Missing execution not acknowledged", 150)
        require(lost.get("closure") == "Unknown" and not lost.get("finishedAt") and
                lost.get("retryEligible") is False, "Missing execution was marked closed or retryable")
        require(lost.get("reason") == "ExecutionMissing", "Missing pre-apply workflow was not reported")
        self.no_lock(name)
        require(self.state(name) == state, "Interrupted pre-apply workflow changed S3 state")
        self.assert_cm(name)
        # Submit a new intent to recover; an old approval can never bind to the new workflow.
        self.patch(name, inputs={"message": "verified-after-interruption"})
        recovered = self.gate(name, after=pending["sequence"])
        require(recovered["approval"]["workflowUID"] != pending["approval"]["workflowUID"],
                "Recovery reused the deleted workflow")
        self.submit(name, recovered)
        self.done(name, after=recovered["sequence"] - 1)
        self.assert_cm(name, "verified-after-interruption")
        require(self.state(name) != state, "Recovered stack did not advance state")
        self.no_lock(name)

    def security_groups(self, name):
        return json.loads(self.a("ec2", "describe-security-groups", "--filters", f"Name=vpc-id,Values={self.vpc}",
                                 "Name=tag:IaCStackLab,Values=eks-e2e",
                                 f"Name=tag:IaCStackTestRun,Values={self.run_id}",
                                 f"Name=tag:IaCStackStack,Values={name}").stdout)["SecurityGroups"]

    def reconciliation_triggers(self):
        name, other = "compose-request", "compose-unauthorized"
        resource = "iacstackreconcilerequests"
        actor = "requester"
        self.new(name, "aws", aws=True)
        self.submit(name, self.gate(name))
        initial = self.done(name)
        version = self.state(name)
        groups = self.security_groups(name)
        require(len(groups) == 1, "Expected one scoped disposable security group")
        group = groups[0]["GroupId"]
        target_uid = self.get("iacstack", name)["metadata"]["uid"]
        self.apply(
            body("ServiceAccount", actor, self.ns),
            body("IaCStackReconcileRequest", name, self.ns, "iacstack.io/v1alpha1",
                 spec={"stackUID": target_uid, "sequence": 0}),
            body("IaCStackReconcileRequest", other, self.ns, "iacstack.io/v1alpha1",
                 spec={"stackUID": target_uid, "sequence": 0}),
        )
        self.bind(actor, [actor], [
            dict(apiGroups=["iacstack.io"], resources=[resource], resourceNames=[name], verbs=["get", "patch"]),
        ])
        # Short-lived EKS API token and lab CA; no admin kubeconfig/context fallback.
        cfg = json.loads(self.k("config", "view", "--raw", "--flatten", "--minify", "-o", "json").stdout)
        cluster = cfg["clusters"][0]["cluster"]
        require("certificate-authority-data" in cluster and not cluster.get("insecure-skip-tls-verify"),
                "EKS certificate must be pinned")
        creds = {"apiVersion": "v1", "kind": "Config", "current-context": "requester",
                 "clusters": [{"name": "lab", "cluster": cluster}],
                 "contexts": [{"name": "requester", "context": {"cluster": "lab", "user": "requester"}}],
                 "users": [{"name": "requester", "user": {
                     "token": self.k("create", "token", actor, "--duration=15m").stdout.strip()}}]}
        with tempfile.TemporaryDirectory(dir=self.output) as location:
            delegated = Path(location) / "kubeconfig"
            delegated.touch(mode=0o600)
            delegated.write_text(json.dumps(creds))

            def request(ns, slot, sequence):
                return command("kubectl", "--kubeconfig", str(delegated), "-n", ns, "patch", resource, slot,
                               "--type=merge", "-p", json.dumps({"spec": {"sequence": sequence}}), check=False)

            require("Forbidden" in request(self.ns, other, 1).stderr, "Request not denied for wrong slot")
            require("Forbidden" in request("default", name, 1).stderr, "Request not denied for wrong namespace")
            for verb, kind in (("patch", "iacstacks"), ("create", "iacstackapprovals")):
                check = command("kubectl", "--kubeconfig", str(delegated), "-n", self.ns,
                                "auth", "can-i", verb, kind + ".iacstack.io", check=False)
                require(check.stdout.strip() == "no", "Request identity has unrelated write permission")

            # Controlled drift on one tag, via the existing Pod Identity (not the GitHub IAM role).
            mutator = "request-drift"
            self.apply(body("Job", mutator, self.ns, "batch/v1", spec={
                "backoffLimit": 0, "activeDeadlineSeconds": 120,
                "template": {"spec": {"restartPolicy": "Never", "serviceAccountName": self.sa,
                    "containers": [{"name": "tag-fixture", "image": self.images[self.engine],
                        "command": ["aws", "ec2", "create-tags", "--region", os.environ["AWS_REGION"],
                                    "--resources", group,
                                    "--tags", "Key=Message,Value=external-reconciliation-test"]}]}},
            }))
            self.k("wait", "--for=condition=complete", "job/" + mutator, "--timeout=125s", timeout=135)
            value = lambda: next(t["Value"] for t in self.security_groups(name)[0]["Tags"] if t["Key"] == "Message")
            wait(lambda: value() == "external-reconciliation-test", "AWS tag drift visible", 60)
            require(request(self.ns, name, 1).returncode == 0, "Named requester was rejected")
            pending = self.gate(name, after=initial["sequence"])
            require(pending["trigger"] == "OnDemand" and self.state(name) == version and
                    value() == "external-reconciliation-test", "Request bypassed approval")
            require(request(self.ns, name, 1).returncode == 0, "Duplicate should be a harmless no-op")
            self.k("rollout", "restart", "deployment/iacstack-controller")
            self.k("rollout", "status", "deployment/iacstack-controller", "--timeout=180s", timeout=200)
            resumed = self.active(name)
            require(resumed["sequence"] == pending["sequence"] and
                    resumed["approval"]["planID"] == pending["approval"]["planID"] and
                    value() == "external-reconciliation-test", "Restart replayed or bypassed the approval")
            self.submit(name, pending)
            repaired = self.done(name, after=initial["sequence"])
            wait(lambda: value() == "reference-configuration", "AWS tag restored", 90)
            require(self.security_groups(name)[0]["GroupId"] == group, "Repair recreated the AWS resource")
            after_repair = self.state(name)
            require(request(self.ns, name, 2).returncode == 0, "Follow-up request was rejected")
            checked = self.done(name, after=repaired["sequence"])
            require(checked.get("reason") == "NoChanges" and self.state(name) == after_repair,
                    "Verified no-op touched state")
            self.no_lock(name)

        scheduled = "compose-calendar"
        self.new(scheduled, "direct")
        first = self.done(scheduled)
        tz_name = "America/Sao_Paulo"
        next_slot = datetime.now(ZoneInfo(tz_name)).replace(second=0, microsecond=0) + timedelta(minutes=2)
        self.patch(scheduled, reconciliation={
            "driftCheckSchedule": {"cron": f"{next_slot.minute} {next_slot.hour} * * *", "timeZone": tz_name}})
        rerun = wait(lambda: (run := self.active(scheduled)).get("trigger") == "DriftCheck"
                     and run.get("sequence", 0) > first["sequence"] and run.get("finishedAt") and run,
                     "Non-UTC calendar through normal drift path", 360)
        require(rerun["result"] == "Ready" and rerun.get("reason") == "NoChanges"
                and rerun["closure"] == "Confirmed" and rerun["sequence"] == first["sequence"] + 1
                and rerun["workflowUID"] != first["workflowUID"] and rerun["triggerSchedule"] == "Cron",
                "Calendar edit caused an extra execution or changed a converged target")

    def aws_state(self):
        name = "compose-aws-state"
        self.new(name, "aws", aws=True, destroy_on_delete=True)
        run = self.gate(name)
        native = self.suite == "tekton-native"
        workflow = self.extension.pr(run) if native else self.workflow(run)
        template = workflow["spec"]["taskRunTemplate"] if native else workflow["spec"]
        require(workflow["metadata"]["namespace"] == self.ns and
                template["serviceAccountName"] == self.sa,
                "AWS workflow did not use the stack namespace and runner ServiceAccount")
        pods = json.loads(self.k("get", "pods", "-l",
                                 ("tekton.dev/pipelineRun=" if native else "workflows.argoproj.io/workflow=") + run["workflow"],
                                 "-o", "json").stdout)["items"]
        require(pods and all(p["metadata"]["namespace"] == self.ns and
                             p["spec"]["serviceAccountName"] == self.sa for p in pods),
                "AWS plan pods did not use the stack namespace and runner ServiceAccount")
        require(not self.security_groups(name), "AWS resources created before approval")
        self.submit(name, run)
        stable = self.done(name)
        groups = self.security_groups(name)
        require(len(groups) == 1 and not groups[0]["IpPermissions"] and not groups[0]["IpPermissionsEgress"],
                "Expected exactly one disposable security group with no traffic permitted")
        self.state(name)
        self.no_lock(name)
        destroy = self.destroy_gate(name, stable)
        self.submit(name, destroy)
        def deleted():
            current = self.get("iacstack", name, missing=True)
            if current is None:
                return True
            run = current.get("status", {}).get("execution", {})
            if run.get("sequence", 0) >= destroy["sequence"] and run.get("finishedAt"):
                require(run.get("result") == "Destroyed",
                        f"IaCStack destroy did not finish: {run.get('result')}, {run.get('reason')}")
            return False

        wait(deleted, "IaCStack destroy did not finish")
        require(not self.security_groups(name), "IaCStack destroy left an AWS security group")
        self.no_lock(name)

    def adoption(self):
        name = "compose-adoption"
        self.new(name, "adoption")
        pending = self.gate(name)
        require(not self.cm(name), "Custom workflow changed target before approval")
        self.fetch_review(pending)
        self.submit(name, pending)
        run = self.done(name)
        self.assert_cm(name)
        self.state(name)
        command("python3", "tests/eks/adoption/assert_workflow.py", "approve", data=json.dumps(self.workflow(run)))

    @contextmanager
    def terminal_identity(self):
        # No admin impersonation inside the terminal command. Only the
        # short-lived token and the current cluster CA reach kubectl.
        token = self.k("create", "token", "reviewer", "--duration=10m").stdout.strip()
        cluster = json.loads(self.k("config", "view", "--raw", "--flatten", "--minify", "-o", "json").stdout)["clusters"][0]["cluster"]
        require(cluster.get("server", "").startswith("https://") and cluster.get("certificate-authority-data") and
                not cluster.get("insecure-skip-tls-verify"), "Expected a TLS-pinned Kubernetes kubeconfig")
        sanitized = {"server": cluster["server"], "certificate-authority-data": cluster["certificate-authority-data"]}
        credentials = {
            "apiVersion": "v1", "kind": "Config", "current-context": "terminal",
            "clusters": [{"name": "session", "cluster": sanitized}],
            "users": [{"name": "reviewer", "user": {"token": token}}],
            "contexts": [{"name": "terminal", "context": {"cluster": "session", "user": "reviewer", "namespace": self.ns}}],
        }
        with tempfile.TemporaryDirectory(prefix="iacstack-terminal-", dir=self.output) as path:
            kubeconfig = Path(path) / "kubeconfig.json"
            kubeconfig.write_text(json.dumps(credentials))
            kubeconfig.chmod(0o600)
            terminal = {
                "PATH": f"{os.environ['EKS_TERMINAL_BIN']}:{os.environ['PATH']}",
                "HOME": path, "KUBECONFIG": str(kubeconfig),
                "IACSTACK_ARGO_TOKEN": token,
                "CURL_CA_BUNDLE": os.environ["EKS_TERMINAL_CA"],
                "NO_PROXY": "127.0.0.1,localhost",
            }
            yield terminal

    def custom_terminal_step(self, name, run, terminal):
        def plugin(*args, check=True):
            return command("kubectl", "iacstack", args[0], name, *args[1:], check=check, env=terminal)

        # The no-namespace spelling uses the reviewer's current kube context.
        steps = plugin("steps").stdout
        rows = [line.split("\t") for line in steps.splitlines()]
        custom = [row for row in rows if len(row) >= 4 and row[0] == "team-check"]
        require(len(custom) == 1 and custom[0][2] == "Succeeded",
                "Terminal steps did not identify the succeeded custom step")
        node_id = custom[0][3]
        require(bool(node_id), "Terminal steps did not expose the workflow node ID")
        global_list = plugin("artifacts", "--namespace", self.ns).stdout
        require("plan-review-text" in global_list, "Terminal did not list the plan artifact")
        scoped_list = plugin("artifacts", "-n", self.ns, "--step", "team-check").stdout
        rows = [line.split("\t") for line in scoped_list.splitlines()]
        require({row[2] for row in rows if len(row) >= 3 and row[0] == "team-check"} ==
                {"team-report", "team-notes"} and "plan-review-text" not in scoped_list,
                "Terminal did not scope artifact listing to both outputs of the requested step")
        live = plugin("logs", "-n", self.ns, "--step", "team-check").stdout
        require("custom-step-log" in live, "Terminal did not read the custom step's actual Pod log")
        pods = json.loads(self.k("get", "pods", "-l",
                                 f"workflows.argoproj.io/workflow={run['workflow']}", "-o", "json").stdout)["items"]
        matches = [p["metadata"]["name"] for p in pods if
                   p["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-id") == node_id]
        require(len(matches) == 1, "Expected the exact custom step Pod")
        self.k("delete", "pod", matches[0], "--wait=true", "--timeout=60s")
        require(not self.get("pod", matches[0], missing=True), "Custom check Pod still exists")
        report = plugin("artifacts", "-n", self.ns, "--step", "team-check", "--artifact", "team-report").stdout
        notes = plugin("artifacts", "-n", self.ns, "--node", node_id, "--artifact", "team-notes").stdout
        require(report.strip() == "custom-report-body" and notes.strip() == "custom-notes-body",
                "Terminal returned the wrong retained output after deleting the Pod")
        invalid = plugin("artifacts", "-n", self.ns, "--step", "team-check",
                         "--artifact", "not-published", check=False)
        require(invalid.returncode != 0 and not invalid.stdout.strip(),
                "The terminal returned content for an undeclared artifact")
        require(self.active(name)["approvalState"] == "Pending",
                "Reading custom artifacts unexpectedly changed approval state")
        require(not self.cm(name), "Read-only commands changed the target before approval")
        self.state_absent(name)

    def terminal_review(self, name, run, expected, *, exercise_steps=False):
        gate = run["approval"]
        self.delete_plan_pod(run)
        with self.argo_forward() as url, self.terminal_identity() as terminal:
            terminal["IACSTACK_ARGO_URL"] = url
            # Use the installed plugin through kubectl, as a reviewer would.
            listing = command("kubectl", "get", "iacstacks", "-n", self.ns, "-o", "wide", env=terminal).stdout
            rows = [line.split() for line in listing.splitlines() if line.split() and line.split()[0] == name]
            require(len(rows) == 1 and gate["workflow"] in rows[0] and "ExecutionWaiting" in rows[0],
                    "kubectl did not list the waiting stack with its exact workflow")
            found = json.loads(command("kubectl", "get", "iacstack", name, "-n", self.ns,
                                       "-o", "json", env=terminal).stdout)["status"]["execution"]
            require(found["approvalState"] == "Pending" and found["approval"]["planID"] == gate["planID"]
                    and found["approval"]["workflowUID"] == gate["workflowUID"],
                    "kubectl get did not identify the exact current review")
            if exercise_steps:
                self.custom_terminal_step(name, run, terminal)
            plan = command("kubectl", "iacstack", "plan", name, "-n", self.ns, env=terminal).stdout
            import hashlib
            preview = gate["preview"]
            require(preview["workflowUID"] == gate["workflowUID"] and
                    preview["sha256"] == hashlib.sha256(plan.encode()).hexdigest() != gate["planID"],
                    "Terminal preview does not match the bytes published by the trusted plan step")
            require("kubernetes_config_map_v1.example" in plan and all(x in plan for x in expected),
                    "Terminal plan did not include the actual desired/detected changes")
            command("kubectl", "iacstack", "approve", name, "-n", self.ns, "--plan-id", gate["planID"],
                    "--field", "chg=CHG-EKS-TERMINAL", env=terminal)
        submitted = self.get("iacstackapproval", gate["recordName"])
        require(submitted["spec"]["reviewDigest"] == gate["preview"]["sha256"] and
                submitted["spec"]["planID"] == gate["planID"] and
                submitted["spec"]["workflowUID"] == gate["workflowUID"] and
                submitted["spec"]["fields"]["chg"] == "CHG-EKS-TERMINAL",
                "Terminal did not create the decision for the reviewed plan")

    def terminal(self):
        name = "compose-terminal"
        desired = "terminal-expected-value"
        external = "terminal-external-drift"
        self.new(name, "terminal", message=desired, drift="90s")
        initial = self.gate(name)
        require(not self.cm(name), "Initial change applied before the terminal decision")
        self.state_absent(name)
        self.terminal_review(name, initial, (desired,), exercise_steps=True)
        stable = self.done(name, after=initial["sequence"] - 1)
        require(stable["reason"] == "Verified", "Initial apply was not verified")
        self.assert_cm(name, desired)
        uid = self.cm(name)["metadata"]["uid"]
        version = self.state(name)
        original = self.get("iacstack", name)["metadata"]["generation"]
        self.k("patch", "cm", name, "--type=merge", "-p", json.dumps({"data": {"message": external}}))
        pending = self.gate(name, after=stable["sequence"])
        require(pending["trigger"] == "DriftCheck" and
                self.get("iacstack", name)["metadata"]["generation"] == original,
                "Expected a true timer-triggered drift, not a Git/spec change")
        require(pending["approval"]["planID"] != initial["approval"]["planID"], "Drift reused the original plan ID")
        self.edit_pending_drift(name, pending)
        self.assert_cm(name, external)
        require(self.state(name) == version, "Drift was written to S3 before review")
        self.terminal_review(name, pending, (external, desired))
        repaired = self.done(name, after=stable["sequence"])
        require(repaired["reason"] == "Verified" and repaired["closure"] == "Confirmed"
                and repaired["workflowUID"] == pending["workflowUID"],
                "Original reviewed drift attempt did not finish")
        self.assert_cm(name, desired)
        require(self.cm(name)["metadata"]["uid"] == uid and self.state(name) != version,
                "Repair did not update the same Kubernetes resource and remote state")
        self.no_lock(name)

    def supersession(self):
        name = "compose-supersession"
        first, stale, desired = "initial-value", "superseded-value", "current-value"
        self.new(name, "manual", message=first)
        initial = self.gate(name)
        self.submit(name, initial)
        stable = self.done(name, after=initial["sequence"] - 1)
        baseline = self.state(name)
        self.assert_cm(name, first)
        uid = self.cm(name)["metadata"]["uid"]

        self.patch(name, inputs={"message": stale})
        old_run = self.gate(name, after=stable["sequence"])
        self.patch(name, inputs={"message": desired})
        current = self.gate(name, after=old_run["sequence"])
        old_gate, current_gate = old_run["approval"], current["approval"]
        for key in ("workflowUID", "recordName", "planID"):
            require(old_gate[key] != current_gate[key], f"Supersession reused {key}")
        if self.suite == "tekton-native":
            self.extension.refused(old_run)
        else:
            old_workflow = self.workflow(old_run)
            require(old_workflow["status"]["phase"] in ("Error", "Failed"), "Superseded workflow is not terminal")
            require(not any(n.get("displayName") == "apply" and n.get("phase") not in ("Skipped", "Omitted")
                            for n in old_workflow["status"].get("nodes", {}).values()), "Superseded workflow ran Apply")

        # A late but otherwise valid decision for A must never resume B.
        self.submit(name, old_run)
        # Even when a client assigns the old saved Plan ID to B's record, the
        # controller must reject it while B waits, rather than apply either plan.
        self.submit(name, current, plan=old_gate["planID"])
        wait(lambda: self.active(name).get("approvalState") == "InvalidDecision",
             "Expected controller to reject the superseded plan ID", 45)
        self.assert_cm(name, first)
        require(self.state(name) == baseline, "Late approval mutated persisted state")
        self.no_lock(name)

        self.k("delete", "iacstackapproval", current_gate["recordName"])
        self.submit(name, current)
        applied = self.done(name, after=old_run["sequence"])
        require(applied["reason"] == "Verified" and applied["workflowUID"] == current_gate["workflowUID"],
                "The current approval did not verify the exact replacement execution")
        self.assert_cm(name, desired)
        require(self.cm(name)["metadata"]["uid"] == uid and self.state(name) != baseline,
                "Current approval did not update the retained target and its state")
        self.no_lock(name)

    def apply_interruption(self):
        name = "compose-apply-interrupt"
        second = f"{name}-second"
        self.new(name, "manual", message="baseline", module=INTERRUPTION_MODULE)
        first = self.gate(name)
        self.submit(name, first)
        stable = self.done(name, after=first["sequence"] - 1)
        origin_version = self.state(name)
        identifiers = {n: self.cm(n)["metadata"]["uid"] for n in (name, second)}
        for n in identifiers:
            self.assert_cm(n, "baseline")

        self.patch(name, inputs={"message": "interrupt-middle"})
        interrupted = self.gate(name, after=stable["sequence"])
        self.submit(name, interrupted)

        def applying_with_lock():
            phase = self.active(name).get("phase")
            first_map = self.cm(name)
            if not first_map or first_map.get("data", {}).get("message") != "interrupt-middle":
                return None
            self.assert_cm(second, "baseline")
            if phase != "Applying" or not self.state_lock(name):
                return None
            if self.suite == "tekton-native":
                return self.extension.apply_pod(interrupted)
            nodes = self.workflow(interrupted)["status"].get("nodes", {})
            active = [ident for ident, n in nodes.items() if n.get("displayName") == "apply" and n.get("phase") == "Running"]
            require(len(active) <= 1, "More than one Apply node was active")
            if not active:
                return None
            pods = json.loads(self.k("get", "pods", "-l",
                                     f"workflows.argoproj.io/workflow={interrupted['workflow']}", "-o", "json").stdout)
            matches = [pod["metadata"]["name"] for pod in pods["items"] if
                       pod.get("status", {}).get("phase") == "Running" and
                       pod["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-id") == active[0]]
            require(len(matches) <= 1, "More than one Apply Pod was active")
            return matches[0] if matches else None

        pod = wait(applying_with_lock, "No live partial mutation with an active Terraform state lock", 180)
        during_version = self.state(name)
        progress("apply_interruption=FIRST_UPDATED_SECOND_UNCHANGED_LOCK_HELD")
        # Trigger a real Pod deletion. Terraform/OpenTofu handles one graceful
        # interrupt. A surviving stale lock is a release-gate failure, not removed by this suite.
        self.k("delete", "pod", pod, "--grace-period=30", "--wait=true", "--timeout=75s", timeout=85)
        require(not self.get("pod", pod, missing=True), "Interrupted Apply Pod still exists")
        failed = wait(lambda: (r := self.active(name)).get("reason") == "OutcomeUncertain" and r,
                      "Post-claim interruption did not fail closed", 240)
        require(failed.get("closure") == "Unknown" and not failed.get("finishedAt") and
                failed.get("retryEligible") is False and failed.get("retryBlockedReason") == "OutcomeUncertain",
                "Post-claim failure was incorrectly marked retryable")
        require(failed["sequence"] == interrupted["sequence"], "Failed apply was replaced without review")
        self.assert_cm(name, "interrupt-middle")
        self.assert_cm(second, "baseline")
        self.state(name)  # Encrypted, versioned backend must still be readable.
        self.no_lock(name)
        progress("apply_interruption=POD_GONE_STATE_READABLE_LOCK_RELEASED")

        self.patch(name, inputs={"message": "recovered"})
        recovery = self.gate(name, after=failed["sequence"])
        require(recovery["approval"]["planID"] != interrupted["approval"]["planID"] and
                recovery["approval"]["workflowUID"] != interrupted["approval"]["workflowUID"],
                "Recovery reused the interrupted execution or plan")
        self.submit(name, recovery)
        verified = self.done(name, after=failed["sequence"])
        require(verified["reason"] == "Verified", "Recovery did not verify its live changes")
        for n, identity in identifiers.items():
            self.assert_cm(n, "recovered")
            require(self.cm(n)["metadata"]["uid"] == identity, "Recovery recreated an existing live target")
        require(self.state(name) not in (origin_version, during_version),
                "Recovery did not persist a new remote state version")
        self.no_lock(name)

    def diagnostics(self):
        if not self.namespace_created:
            return
        # These files can contain private state references and may only go to
        # the lab evidence store; report.sh never uploads them as public artifacts.
        records = {}
        for resource in ("iacstacks", "pipelineruns" if self.suite == "tekton-native" else "workflows", "pods", "events"):
            p = self.k("get", resource, "-o", "json", check=False)
            if p.returncode == 0:
                records[resource] = json.loads(p.stdout)
        (self.output / "diagnostics.json").write_text(json.dumps(records))
        logs = self.k("logs", "-l", "app=iacstack-controller", "--tail=300", check=False)
        (self.output / "controller.log").write_text(logs.stdout + logs.stderr)
        self.failed_pod_logs(records.get("pods", {}).get("items", []))

    def failed_pod_logs(self, pods):
        # Read only failed workload Pods in this run's private test namespace.
        failed = [pod for pod in pods if pod.get("status", {}).get("phase") == "Failed"
                  and pod.get("metadata", {}).get("labels", {}).get(
                      "tekton.dev/pipelineRun" if getattr(self,"suite",None)=="tekton-native"
                      else "workflows.argoproj.io/workflow")]
        failed.sort(key=lambda pod: pod["metadata"].get("creationTimestamp", ""), reverse=True)
        if not failed:
            return
        with (self.output / "failed-pods.log").open("w") as report:
            for pod in failed[:8]:
                name = pod["metadata"]["name"]
                try:
                    p = self.k("logs", name, "--all-containers=true", "--prefix=true",
                               "--tail=150", "--limit-bytes=65536", check=False, timeout=15)
                except subprocess.TimeoutExpired:
                    report.write(f"\n--- {name}: log collection timed out ---\n")
                    continue
                if getattr(self, "suite", None) == "tekton-native":
                    # Original logs stay in the same private evidence store as Argo.
                    # Never print an exception, command arguments or user content.
                    for needle, stage in (
                        ("Permission denied", "file-access"), ("AccessDenied", "aws-denied"),
                        ("No such file or directory", "missing-file"), ("is forbidden", "rbac"),
                        ("execution binding or plan mismatch", "binding"), ("validate.sh", "validate"),
                        ("plan.sh", "plan"), ("apply.sh", "apply"), ("checkov.py", "checkov"),
                        ("opa.sh", "opa"), ("evaluate.sh", "policy-gate"),
                        ("PutObject", "upload"), ("GetObject", "download"),
                        ("Error acquiring the state lock", "lock"), ("No valid credential", "aws-identity"),
                        ("Failed to install provider", "provider"), ("No space left", "disk"),
                        ("Error: Invalid", "invalid"), ("error: failed to create", "create"),
                    ):
                        if needle in p.stdout or needle in p.stderr:
                            progress(f"native_diagnostic={stage}")
                report.write(f"\n--- {name} ---\n")
                report.write(p.stdout + p.stderr)

    def close(self):
        if not self.namespace_created:
            return
        cleanup_errors = []
        if self.extension:
            try:
                self.extension.close()
            except Exception as exc:
                cleanup_errors.append("extension cleanup: " + type(exc).__name__)
        if self.qualification:
            try:
                self.qualification.close()
            except Exception as exc:
                cleanup_errors.append("v050 companion cleanup: " + type(exc).__name__)
        # Retain only this disposable namespace's fixtures. Let the controller
        # remove their finalizers before removing its Deployment.
        for name in self.names:
            item = self.get("iacstack", name, missing=True)
            if item and not item["metadata"].get("deletionTimestamp"):
                self.patch(name, lifecycle={"deletionPolicy": "Retain"})
                self.k("delete", "iacstack", name, "--wait=false")
        if self.names:
            try:
                wait(lambda: not json.loads(self.k("get", "iacstacks", "-o", "json").stdout)["items"],
                     "Fixture finalizers did not clear", 120)
            except TimeoutError as exc:
                cleanup_errors.append(str(exc))
        # Stop surviving attempts before deleting infrastructure fixtures or their claim RBAC.
        if self.release and self.get("deployment", "iacstack-controller", missing=True):
            # Avoid redispatch while removing incomplete workflows.
            self.k("scale", "deployment/iacstack-controller", "--replicas=0")
            wait(lambda: not json.loads(self.k("get", "pods", "-l", "app=iacstack-controller",
                                               "-o", "json").stdout)["items"], "Controller did not stop", 120)
        # A failed Pod Identity probe may precede even the installation of the CRDs.
        if self.release or self.names:
            self.k("delete", "pipelinerun" if self.suite == "tekton-native" else "workflow",
                   "--all", "--cascade=foreground", "--timeout=150s", timeout=165)
        for name in self.names:
            for group in self.security_groups(name):
                # AWS runner owns ordinary destroy. This fallback only removes an exact, tagged test SG.
                require(any(t["Key"] == "IaCStackSession" and t["Value"] == self.session for t in group["Tags"]),
                        "Refusing to clean a group without the expected session tag")
                self.a("ec2", "delete-security-group", "--group-id", group["GroupId"])
        if self.release:
            command("helm", "uninstall", "iacstack-controller", "-n", self.ns, check=False)
        try:
            self.k("delete", "namespace", self.ns, "--wait=true", "--timeout=120s", timeout=135)
        finally:
            if self.association:
                self.a("eks", "delete-pod-identity-association", "--cluster-name", self.cluster, "--association-id",
                       self.association)
        require(not cleanup_errors, "; ".join(cleanup_errors))


def native_segment(selected, suite, segment):
    if not segment:
        return selected
    require(suite == "tekton-native", "Only the native suite supports segments")
    first = selected.index("apply-interruption")
    if segment == "tekton-apply":
        return selected[first:first + 1]
    if segment == "tekton-requests":
        return selected[selected.index("v050-ondemand"):]
    require(segment == "tekton-tail", "Unknown native segment")
    return selected[first + 1:]


def main():
    global PROGRESS_CONTEXT
    suite = os.environ["EKS_TEST_SUITE"]
    engine = os.environ["EKS_TEST_ENGINE"]
    require(engine in ("terraform", "tofu") and suite in CASES, "Unsupported homologation request")
    from v050.profile import selected_cases
    selected = selected_cases(CASES[suite], suite, os.environ.get("EKS_QUALIFICATION_PROFILE"))
    selected = native_segment(selected, suite, os.environ.get("EKS_NATIVE_SEGMENT"))
    result_path = Path(os.environ["EKS_PUBLIC_RESULTS"])
    records = {case: "NOT_RUN" for case in selected}
    records["cleanup"] = "NOT_RUN"
    lab = None
    PROGRESS_CONTEXT = (engine, "setup")
    started = time.monotonic()
    progress("status=START")
    try:
        lab = Lab()
        lab.setup()
        progress(f"status=PASS elapsed_s={time.monotonic()-started:.2f}")
        for case in selected:
            PROGRESS_CONTEXT = (engine, case)
            started = time.monotonic()
            progress("status=START")
            try:
                if suite == "tekton-native":
                    lab.extension.run(case)
                elif case.startswith("v050-"):
                    require(lab.qualification is not None, "Missing protected qualification companion")
                    getattr(lab.qualification, case.removeprefix("v050-"))()
                elif suite in ("rfc", "impact", "window", "tekton"):
                    lab.extension.run(case)
                elif case in NAMES:
                    lab.pipeline(case)
                else:
                    getattr(lab, case.replace("-", "_"))()
            except Exception:
                records[case] = "FAIL"
                # Emit only static source locations. All actual API text stays private.
                roots = Path(__file__).resolve().parents[1]
                for frame in traceback.extract_tb(sys.exc_info()[2]):
                    file = Path(frame.filename).resolve()
                    if file.is_relative_to(roots) and file.name in ("run.py", "profile.py", "observability.py", "tekton.py", "matrix.py", "infra.py"):
                        progress(f"fixture={file.name} line={frame.lineno}")
                progress(f"status=FAIL elapsed_s={time.monotonic()-started:.2f}")
                traceback.print_exc()
                break # Fail closed; do not use a compromised test namespace for later tests.
            else:
                records[case] = "PASS"
                progress(f"status=PASS elapsed_s={time.monotonic()-started:.2f}")
    except Exception:
        progress(f"status=FAIL elapsed_s={time.monotonic()-started:.2f}")
        traceback.print_exc()
    finally:
        for case in selected:
            if records[case] == "NOT_RUN":
                PROGRESS_CONTEXT = (engine, case)
                progress("status=NOT_RUN reason=earlier-stage-failed")
        PROGRESS_CONTEXT = (engine, "cleanup")
        started = time.monotonic()
        if lab and lab.namespace_created:
            progress("status=START")
        if lab:
            try:
                lab.diagnostics()
            except Exception:
                traceback.print_exc()
            try:
                lab.close()
            except Exception:
                records["cleanup"] = "FAIL"
                traceback.print_exc()
            else:
                if lab.namespace_created:
                    records["cleanup"] = "PASS"
        if records["cleanup"] == "NOT_RUN":
            progress("status=NOT_RUN reason=no-test-namespace")
        else:
            progress(f"status={records['cleanup']} elapsed_s={time.monotonic()-started:.2f}")
        with result_path.open("a") as f:
            for case, status in records.items():
                print(f"{engine}-{case}\t{status}", file=f)
    return 0 if all(x == "PASS" for x in records.values()) else 1


if __name__ == "__main__":
    sys.modules["run"] = sys.modules[__name__]
    sys.exit(main())

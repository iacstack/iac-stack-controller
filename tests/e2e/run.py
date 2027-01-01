#!/usr/bin/env python3
"""Provisiona um Kind descartável e exercita o IaCStack de ponta a ponta."""
import argparse
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
import uuid

import yaml


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CONTROLLER = ROOT / "config/controller"
FIXTURES = HERE / "fixtures"
PIPELINE = FIXTURES / "governed"
QUICKSTART = ROOT / "website/static/examples/quickstart"
CHART = ROOT / "charts/iacstack-controller"
ENGINE_TARGETS = {"tofu": "opentofu", "terraform": "terraform"}
WORKFLOWS = "argo-workflows"
STACKS = "platform-system"
TARGET = "e2e-target"
SOURCE = "git://fixture-git.argo-workflows.svc.cluster.local/fixture"
BASELINE = "10.81.0.0/16"
CHANGE = "10.82.0.0/16"
EXTERNAL = "10.99.0.0/16"
S3_ENDPOINT = "http://artifact-store.argo-workflows.svc.cluster.local:9000"
ARGO_CHART = "argo-workflows-2.0.20"
ARGO_CHART_URL = f"https://github.com/argoproj/argo-helm/releases/download/{ARGO_CHART}/{ARGO_CHART}.tgz"
ARGO_CHART_SHA256 = "df3d4983a9718ab439da50073069fc952ab355a753e74888b6c5137b2e22ebf5"


def command(*args, data=None, capture=True, check=True):
    process = subprocess.run(
        [str(arg) for arg in args], input=data, text=True,
        capture_output=capture, cwd=ROOT, timeout=900,
    )
    if check and process.returncode:
        raise RuntimeError(f"{' '.join(map(str, args))}: {process.stderr or process.stdout or process.returncode}")
    return process


def require(predicate, message):
    if not predicate:
        raise AssertionError(message)


def download_argo_chart(destination):
    for attempt in range(1, 4):
        # A fresh release URL avoids a cached redirect with an expired asset token.
        request = Request(f"{ARGO_CHART_URL}?iacstack-e2e={uuid.uuid4().hex}",
                          headers={"Cache-Control": "no-cache"})
        try:
            with urlopen(request, timeout=30) as response:
                payload = response.read()
        except (URLError, TimeoutError) as error:
            if attempt == 3:
                raise RuntimeError(f"Falha ao baixar o chart {ARGO_CHART}: {error}") from error
            print(f"Download do chart {ARGO_CHART} falhou (tentativa {attempt}/3): {error}", flush=True)
            time.sleep(2 * attempt)
            continue
        require(hashlib.sha256(payload).hexdigest() == ARGO_CHART_SHA256,
                f"Checksum inválido para o chart {ARGO_CHART}.")
        destination.write_bytes(payload)
        return


def configmap(name, namespace, data):
    return {
        "apiVersion": "v1", "kind": "ConfigMap",
        "metadata": {"name": name, "namespace": namespace}, "data": data,
    }


def scope_claim_role(role, stack, controller_claim):
    # The legacy lab patches one stack. The controller-mediated lab creates
    # claims in the fixture namespace. A create request has no resource name
    # at RBAC evaluation time. Keep the source create rule exactly as written.
    expected = {"iacstacks": ["get"]}
    expected.update({"iacstackclaims": ["create"]} if controller_claim else {"iacstacks/status": ["patch"]})
    for rule in role["rules"]:
        resource, = rule["resources"]
        require(rule["apiGroups"] == ["iacstack.io"] and resource in expected and
                rule["verbs"] == expected.pop(resource), "Unexpected fixture claim permissions")
        if resource == "iacstackclaims":
            require("resourceNames" not in rule, "Create cannot be restricted by resourceNames")
        else:
            require(rule.get("resourceNames"), "Expected named fixture stacks")
            rule["resourceNames"] = [stack]
    require(not expected, "Missing fixture claim permissions")


def reference_script():
    script = (PIPELINE / "pipeline.sh").read_text()
    resolver = (HERE / "resolve-local.sh").read_text().rstrip()
    script, resolved = re.subn(r"(?ms)^resolve\(\) \{.*?^\}", lambda _: resolver, script)
    binding = 'bind_state() {\n  [[ "$(bound .binding)" == "kind:e2e-target/$(value .intent.stack)" ]]\n}'
    script, bound = re.subn(r"(?ms)^bind_state\(\) \{.*?^\}", lambda _: binding, script)
    require((resolved, bound) == (1, 1), "Ajuste os pontos de integração do runner local.")
    region = 'export AWS_REGION="$(bound .backend.region)"'
    require(script.count(region) == 1, "Atualize a adaptação local da região do backend.")
    claim = '    iacstack authorization claim --token "$PLAN_HASH" || {'
    require(script.count(claim) == 1, "Atualize o ponto de pausa anterior ao claim.")
    # Ativo só na fixture de corrida entre aprovação e claim.
    before_claim = '''    if [[ "$(value .intent.stack)" == approved-stale ]]; then
      echo E2E_BEFORE_CLAIM
      while [[ "$(kubectl -n e2e-target get cm control-approved-stale -o jsonpath='{.data.mode}')" == preclaim ]]; do
        sleep 1
      done
    fi
'''
    return script.replace(region, "export AWS_REGION=us-east-1").replace(claim, before_claim + claim)


def parameter(name, global_name=None, path=None):
    return {
        "name": name, "globalName": global_name or name,
        "valueFrom": {"path": path or f"/tmp/{name}", "default": ""},
    }


def independent_template(name, claim, image, engine):
    def task(stage, outputs):
        env = [
            {"name": "INTENT", "value": "{{workflow.parameters.intent}}"},
            {"name": "WORKFLOW", "value": "{{workflow.name}}"},
            {"name": "REQUIRES_CLAIM", "value": str(claim).lower()},
        ]
        if stage == "mutate":
            env.extend([
                {"name": "REVISION", "value": "{{workflow.outputs.parameters.fixture-revision}}"},
                {"name": "IACSTACK_E2E_ENGINE", "value": engine},
            ])
            if claim:
                env.append({"name": "IACSTACK_WORKFLOW_UID", "value": "{{workflow.uid}}"})
        return {
            "name": stage, "activeDeadlineSeconds": 180,
            "container": {
                "image": image, "imagePullPolicy": "IfNotPresent",
                "command": ["bash", "/fixture/independent.sh"], "args": [stage], "env": env,
                "volumeMounts": [{"name": "fixture", "mountPath": "/fixture", "readOnly": True}],
            },
            "outputs": {"parameters": outputs},
        }

    stages = ["identify", "request", "mutate"] if claim else ["identify", "mutate"]
    templates = [
        {"name": "run", "steps": [[{"name": stage, "template": stage}] for stage in stages]},
        task("identify", [parameter("resolved-source"), parameter("revision", "fixture-revision")]),
        task("mutate", [parameter("execution-state"), parameter("execution-result")]),
    ]
    if claim:
        templates.append(task("request", [parameter("authorization-request")]))
    return {
        "apiVersion": "argoproj.io/v1alpha1", "kind": "WorkflowTemplate",
        "metadata": {"name": name, "namespace": WORKFLOWS},
        "spec": {
            "entrypoint": "run", "arguments": {"parameters": [{"name": "intent"}]},
            "volumes": [{"name": "fixture", "configMap": {"name": "e2e-fixture"}}],
            "templates": templates,
        },
    }


class Lab:
    def __init__(self, args):
        self.args = args
        self.cluster = f"{getattr(args, 'cluster_prefix', 'iacstack-e2e')}-{uuid.uuid4().hex[:8]}"
        self.diagnostics = Path(args.diagnostics).expanduser().resolve() / self.cluster
        self.kubeconfig = self.diagnostics / "kubeconfig"
        self.created = False
        self.controller_image = f"iacstack-controller:{self.cluster}"
        self.runner_image = f"iacstack-runner:{self.cluster}"
        self.artifacts_image = f"iacstack-artifacts:{self.cluster}"
        self.engine_target = ENGINE_TARGETS[args.engine]
        self.images = [self.controller_image, self.runner_image, self.artifacts_image]
        self.managed = not args.scenario or "managed-approval" in args.scenario
        self.html_report = not args.scenario or "html-report" in args.scenario
        self.s3_state = not args.scenario or "s3-state" in args.scenario
        self.quickstart_image = None
        if not args.scenario or "quickstart" in args.scenario or self.managed or self.html_report or self.s3_state:
            self.quickstart_image = f"iacstack-runner-{self.engine_target}:{self.cluster}"
            self.images.append(self.quickstart_image)
        self.multinamespace = not args.scenario or "multinamespace" in args.scenario
        self.install_via_helm = (self.quickstart_image is not None or self.multinamespace or
                                 "reconciliation-triggers" in (args.scenario or ()))
        self.images_built = False
        self.cli_dir = tempfile.TemporaryDirectory(prefix="iacstack-cli-")

    def cli(self, *args):
        binary = Path(self.cli_dir.name) / "iacstack"
        if not binary.exists():
            command("go", "build", "-mod=readonly", "-trimpath", "-buildvcs=false", "-o", binary, "./cmd/iacstack")
        return command("env", f"KUBECONFIG={self.kubeconfig}", binary, "kubectl", *args).stdout

    def kubectl(self, *args, **kwargs):
        return command("kubectl", "--kubeconfig", self.kubeconfig, *args, **kwargs)

    def helm(self, *args):
        return command("helm", "--kubeconfig", self.kubeconfig, "--namespace", STACKS, *args, capture=False)

    def install_chart(self, *options):
        package = next(self.diagnostics.glob("iacstack-controller-*.tgz"))
        self.helm("upgrade", "--install", "iacstack-controller", package, "--wait", "--timeout", "4m",
                  "--values", self.diagnostics / "controller-values.yaml", *options)

    def chart_config(self):
        deployment = self.get(STACKS, "deployment", "iacstack-controller")
        volumes = deployment["spec"]["template"]["spec"]["volumes"]
        return next(volume["configMap"]["name"] for volume in volumes if volume["name"] == "controller-config")

    def apply(self, *resources):
        return self.kubectl("apply", "-f", "-", data=yaml.safe_dump_all(resources))

    def get(self, namespace, kind, name=None, *, missing=False, selector=None):
        args = [kind]
        if name:
            args.append(name)
        if selector:
            args.extend(["-l", selector])
        if missing:
            args.append("--ignore-not-found")
        result = self.kubectl("-n", namespace, "get", *args, "-o", "json").stdout
        return json.loads(result) if result.strip() else None

    def wait(self, message, probe, timeout=None):
        deadline = time.monotonic() + (self.args.timeout if timeout is None else timeout)
        while time.monotonic() < deadline:
            value = probe()
            if value:
                return value
            time.sleep(1)
        raise AssertionError(f"Tempo esgotado: {message}")

    def setup(self):
        for tool in ("docker", "kind", "kubectl", "helm", "go", "curl"):
            require(shutil.which(tool), f"Dependência ausente: {tool}")
        command("docker", "info")
        self.diagnostics.mkdir(parents=True, mode=0o700)
        command("docker", "build", "-t", self.controller_image, ROOT, capture=False)
        self.images_built = True
        command("docker", "buildx", "build", "--load", "--target", f"e2e-runner-{self.engine_target}",
                "-t", self.runner_image, ROOT, capture=False)
        if self.quickstart_image:
            command("docker", "buildx", "build", "--load", "--target", f"runner-{self.engine_target}",
                    "-t", self.quickstart_image, ROOT, capture=False)

        command("docker", "build", "-f", HERE / "artifacts.Dockerfile", "-t", self.artifacts_image, HERE, capture=False)
        self.created = True
        command("kind", "create", "cluster", "--name", self.cluster, "--kubeconfig", self.kubeconfig,
                "--wait", "180s", capture=False)
        command("kind", "load", "docker-image", *self.images, "--name", self.cluster, capture=False)
        for namespace in (WORKFLOWS, STACKS, TARGET, "e2e-state"):
            self.kubectl("create", "namespace", namespace)

        with tempfile.TemporaryDirectory(prefix="iacstack-argo-chart-") as chart_dir:
            chart = Path(chart_dir) / f"{ARGO_CHART}.tgz"
            download_argo_chart(chart)
            extra = []
            if self.managed or self.html_report:
                sdk = [{"name": "AWS_ACCESS_KEY_ID", "value": "iacstack-local"},
                       {"name": "AWS_SECRET_ACCESS_KEY", "value": "iacstack-local-artifacts"},
                       {"name": "AWS_REGION", "value": "us-east-1"}]
                path = Path(chart_dir) / "artifact-sdk.yaml"
                path.write_text(yaml.safe_dump({"executor": {"env": sdk}, "server": {"extraEnv": sdk}}))
                extra = ["-f", path]
            command("helm", "upgrade", "--install", "argo-workflows", chart,
                    "--kubeconfig", self.kubeconfig, "--namespace", WORKFLOWS,
                    "-f", FIXTURES / "argo-values.yaml", *extra,
                    *(["--set", "singleNamespace=false"] if self.multinamespace else []),
                    "--wait", "--timeout", "5m", capture=False)
        self.kubectl("wait", "--for=condition=Established",
                     "crd/workflows.argoproj.io", "crd/workflowtemplates.argoproj.io", "--timeout=180s")

        bundle = yaml.safe_load_all(self.kubectl("kustomize", PIPELINE).stdout)
        docs = [doc for doc in bundle if doc]
        template = next(doc for doc in docs if doc["kind"] == "WorkflowTemplate")
        scripts = next(doc for doc in docs if doc["metadata"]["name"].startswith("iacstack-scripts-"))
        scripts["data"]["pipeline.sh"] = reference_script()

        # O resolver local usa apenas o Git e o backend Kubernetes da fixture.
        unused = {"common", "platform", "profile"}
        spec = template["spec"]
        spec["volumes"] = [volume for volume in spec["volumes"] if volume["name"] not in unused]
        for step in spec["templates"]:
            container = step.get("container", {})
            if step["name"] == "resolve":
                container["env"].append({"name": "IACSTACK_E2E_ENGINE", "value": self.args.engine})
            if container.get("image") == "iacstack-runner:local":
                container["image"] = self.runner_image
            if "volumeMounts" in container:
                container["volumeMounts"] = [v for v in container["volumeMounts"] if v["name"] not in unused]
        expiry = copy.deepcopy(template)
        expiry["metadata"]["name"] = "iacstack-expiry"
        next(step for step in expiry["spec"]["templates"] if step["name"] == "approval")["suspend"]["duration"] = "25s"
        self.apply(*docs, expiry, independent_template("iacstack-independent", False, self.runner_image, self.args.engine),
                   independent_template("iacstack-claim", True, self.runner_image, self.args.engine),
                   configmap("e2e-fixture", WORKFLOWS, {
                       name: (HERE / name).read_text() for name in ("main.tf", "independent.sh")
                   }))
        services = (HERE / "services.yaml").read_text().replace("iacstack-runner:local", self.runner_image)
        services = services.replace("iacstack-artifacts:local", self.artifacts_image)
        self.kubectl("apply", "-f", "-", data=services)
        for namespace in (TARGET, "e2e-state", STACKS):
            self.kubectl("-n", namespace, "create", "rolebinding", "e2e-executor", "--role=e2e-executor",
                         f"--serviceaccount={WORKFLOWS}:iacstack-executor")
        for deployment in ("artifact-store", "fixture-git"):
            self.kubectl("-n", WORKFLOWS, "rollout", "status", f"deployment/{deployment}", "--timeout=240s")
        print(self.kubectl("-n", WORKFLOWS, "exec", "deployment/fixture-git", "--",
                           self.args.engine, "version").stdout, flush=True)
        self.artifact_command("create-bucket", "--bucket", "iacstack-artifacts")

        config = yaml.safe_load((CONTROLLER / "controller-config.yaml").read_text())
        for name, claim in (("iacstack-expiry", True), ("iacstack-independent", False), ("iacstack-claim", True)):
            alias = copy.deepcopy(config["workflows"][0])
            alias.update(name=name, templateRef={"name": name}, contract={"authorization": claim})
            config["workflows"].append(alias)
        if self.quickstart_image:
            quickstart = list(yaml.safe_load_all(self.kubectl("kustomize", QUICKSTART).stdout))
            template = next(doc for doc in quickstart if doc["kind"] == "WorkflowTemplate")
            container = template["spec"]["templates"][0]["container"]
            container["image"] = self.quickstart_image
            # Exercise the real reference runner even when Argo replaces ENTRYPOINT.
            container["command"] = ["bash", "-ec"]
            container["args"] = [
                'dir=/tmp/attempt-tools; digest=$(iacstack execution prepare --dir "$dir"); '
                'exec iacstack execution launch --dir "$dir" --digest "$digest" -- '
                '/bin/bash /lab/scripts/validate-plan-apply.sh'
            ]
            next(var for var in container["env"] if var["name"] == "IAC_ENGINE")["value"] = self.args.engine
            self.apply(*quickstart)
            integration = yaml.safe_load((QUICKSTART / "controller-config.yaml").read_text())
            config["workflows"].extend(integration["workflows"])
            if self.managed:
                self.setup_managed(config)
            if self.html_report:
                self.setup_html_report(config)
            if self.s3_state:
                self.setup_s3_state(config)
        if not self.args.scenario or "ondemand-governance" in self.args.scenario:
            from ondemand_governance import register_workflow
            config = register_workflow(config)
        if self.install_via_helm:
            config["controller"]["watchAllNamespaces"] = False
            config["image"] = {"repository": "iacstack-controller", "tag": self.cluster, "pullPolicy": "Never"}
            (self.diagnostics / "controller-values.yaml").write_text(yaml.safe_dump(config))
            command("helm", "package", CHART, "--destination", self.diagnostics, capture=False)
            self.install_chart()
            return
        self.kubectl("apply", "-f", ROOT / "config/crd/iacstack.yaml",
                     "-f", ROOT / "config/crd/approval.yaml",
                     "-f", ROOT / "config/crd/reconcile-request.yaml",
                     "-f", ROOT / "config/crd/run-request.yaml",
                     "-f", ROOT / "config/crd/claim.yaml",
                     "-f", ROOT / "config/crd/retry-request.yaml",
                     "-f", ROOT / "config/crd/check-request.yaml")
        self.kubectl("wait", "--for=condition=Established", "crd/iacstacks.iacstack.io",
                     "crd/iacstackapprovals.iacstack.io", "crd/iacstackreconcilerequests.iacstack.io",
                     "crd/iacstackrunrequests.iacstack.io", "crd/iacstackclaims.iacstack.io",
                     "crd/iacstackretryrequests.iacstack.io", "crd/iacstackcheckrequests.iacstack.io",
                     "--timeout=120s")
        self.kubectl("apply", "-f", CONTROLLER / "rbac.yaml")
        deployment = yaml.safe_load((CONTROLLER / "deployment.yaml").read_text())
        deployment["spec"]["replicas"] = 1
        deployment["spec"]["template"]["spec"]["containers"][0]["image"] = self.controller_image
        self.apply(deployment, configmap("iacstack-controller-config", STACKS,
                                        {"controller-config.yaml": yaml.safe_dump(config)}))
        self.kubectl("-n", STACKS, "rollout", "status", "deployment/iacstack-controller", "--timeout=240s")

    def setup_artifact_repository(self):
        location = {"s3": {"bucket": "iacstack-artifacts", "endpoint": "artifact-store.argo-workflows.svc.cluster.local:9000",
                           "insecure": True, "useSDKCreds": True}}
        self.apply(configmap("iacstack-managed-artifacts", WORKFLOWS, {"s3": yaml.safe_dump(location)}))
    def explicit_fixture(self, config, source, fixture, diagnostic, *, managed=False, report=False, ttl="24h", s3=False):
        # Load the actual lab YAML. Test overrides select an engine, a local image,
        # and disposable artifact/state endpoints; they do not compose the flow.
        root = ROOT / "examples/composable-pipeline"
        bundle = list(yaml.safe_load_all(self.kubectl("kustomize", root).stdout))
        configs = [obj for obj in bundle if obj["kind"] == "ConfigMap"]
        self.apply(*configs)
        names = f"compose-{source}", f"compose-{fixture}"
        workflow = next(d for d in bundle if d["kind"] == "WorkflowTemplate"
                        and d["metadata"]["name"] == f"iacstack-{names[0]}")
        workflow["metadata"]["name"] = f"iacstack-{names[1]}"
        spec = workflow["spec"]
        options = {p["name"]: p for p in spec["arguments"]["parameters"]}
        options["runner-image"]["value"] = self.quickstart_image
        templates = {t["name"]: t for t in spec["templates"]}
        for template in templates.values():
            container = template.get("container", {})
            if container.get("envFrom"):
                container["env"].append({"name": "IAC_ENGINE", "value": self.args.engine})
            if template["name"] in ("validate", "plan", "apply"):
                require(container["command"] == ["bash"] and
                        container["image"] == "{{workflow.parameters.runner-image}}",
                        "Unexpected reference step")
                container["command"] = ["bash", "-ec", (HERE / "prepare-step.sh").read_text(), "--"]
        def publish(name, path, flag):
            plan = templates["plan"]
            next(v for v in plan["container"]["env"] if v["name"] == flag)["value"] = "true"
            plan["outputs"].setdefault("artifacts", []).append(
                {"name": name, "path": path, "archive": {"none": {}}})
            spec["artifactRepositoryRef"] = {"configMap": "iacstack-managed-artifacts", "key": "s3"}
        if report:
            publish("plan-review", "/tmp/plan.html", "REPORT_ENABLED")
        if managed and "approval-mode" in options:
            options["approval-mode"]["value"] = "managed"
            options["approval-ttl"]["value"] = ttl
            options["require-chg"]["value"] = "true"
            gate = templates["approval"]
            gate["inputs"]["parameters"].append({"name": "chg", "default": ""})
            gate["outputs"]["parameters"].append({"name": "chg", "valueFrom": {"supplied": {}, "default": ""}})
            publish("plan-review-text", "/tmp/plan.txt", "PUBLISH_REVIEW")
        if s3:
            for stage in ("validate", "plan", "apply", "approval-request"):
                if stage not in templates:
                    continue
                env = templates[stage]["container"]["env"]
                env.extend({"name": k, "value": v} for k, v in {
                    "IACSTACK_BACKEND": "s3",
                    "IACSTACK_S3_BUCKET": "iacstack-state-e2e",
                    "IACSTACK_S3_REGION": "us-east-1",
                    "IACSTACK_S3_PREFIX": "kind/e2e",
                }.items())
                if stage not in ("plan", "apply"):
                    continue
                # Point the test SDK at Moto and use only disposable credentials.
                env.extend({"name": k, "value": v} for k, v in {
                    "AWS_ACCESS_KEY_ID": "iacstack-local",
                    "AWS_SECRET_ACCESS_KEY": "iacstack-local-artifacts",
                    "AWS_ENDPOINT_URL_S3": S3_ENDPOINT,
                    "AWS_ENDPOINT_URL_STS": S3_ENDPOINT,
                    "AWS_ENDPOINT_URL_IAM": S3_ENDPOINT,
                    "AWS_EC2_METADATA_DISABLED": "true",
                    "TF_CLI_ARGS_init": "-backend-config=use_path_style=true "
                                        "-backend-config=skip_credentials_validation=true "
                                        "-backend-config=skip_requesting_account_id=true "
                                        "-backend-config=skip_metadata_api_check=true",
                }.items())
        values = yaml.safe_load((root / "controller-values.yaml").read_text())
        alias = next(w for w in values["workflows"] if w["name"] == names[0])
        alias.update(name=names[1], templateRef={"name": workflow["metadata"]["name"]})
        config["workflows"].append(alias)
        if alias["contract"]["authorization"]:
            # Scope each fixture to its own stack; never replace another Role.
            claim_objects = [obj for obj in bundle if obj["kind"] in ("Role", "RoleBinding")]
            for obj in claim_objects:
                obj["metadata"]["name"] += f"-{fixture}"
                if obj["kind"] == "RoleBinding":
                    obj["roleRef"]["name"] = obj["metadata"]["name"]
                else:
                    scope_claim_role(obj, names[1], alias["contract"].get("controllerClaim", False))
            self.apply(*claim_objects)
        self.apply(workflow)
        stack = yaml.safe_load((root / source / "stack.yaml").read_text())
        stack["apiVersion"] = "iacstack.io/v1beta1"
        stack["metadata"]["name"] = names[1]
        stack["spec"]["workflowRef"]["name"] = names[1]
        dest = self.diagnostics / diagnostic
        dest.mkdir(exist_ok=True)
        (dest / f"{names[1]}.yaml").write_text(yaml.safe_dump(stack))

    def setup_managed(self, config):
        self.setup_artifact_repository()
        for lab in ("direct", "manual", "opa", "checkov", "combined"):
            self.explicit_fixture(config, lab, lab, "managed", managed=True)
        self.explicit_fixture(config, "manual", "expire", "expiry", managed=True, ttl="15s")
        self.explicit_fixture(config, "manual", "native", "managed")

    def setup_html_report(self, config):
        self.setup_artifact_repository()
        self.explicit_fixture(config, "direct", "html-report", "html-report", report=True)
        self.explicit_fixture(config, "direct", "no-html-report", "no-html-report")

    def setup_s3_state(self, config):
        # Moto state storage is separate from Argo review artifacts.
        self.artifact_command("create-bucket", "--bucket", "iacstack-state-e2e")
        self.artifact_command("put-bucket-versioning", "--bucket", "iacstack-state-e2e",
                              "--versioning-configuration", "Status=Enabled")
        self.explicit_fixture(config, "direct", "s3-direct", "s3-state", s3=True)
        self.explicit_fixture(config, "combined", "s3-governed", "s3-state", s3=True)

    def artifact_command(self, subcommand, *args):
        return self.kubectl("-n", WORKFLOWS, "exec", "deployment/fixture-git", "--",
                            "aws", "--endpoint-url", S3_ENDPOINT, "s3api", subcommand, *args).stdout

    def stack(self, name):
        return self.get(STACKS, "iacstack", name, missing=True)

    def execution(self, name):
        return (self.stack(name) or {}).get("status", {}).get("execution", {})

    def workflows(self, name):
        return self.get(WORKFLOWS, "workflow", selector=f"iacstack.io/stack-name={name}")["items"]

    def active_workflow(self, name):
        workflow = self.execution(name).get("workflow")
        return self.get(WORKFLOWS, "workflow", workflow, missing=True) if workflow else None

    def reason(self, name):
        conditions = (self.stack(name) or {}).get("status", {}).get("conditions", [])
        return next((c["reason"] for c in conditions if c["status"] == "True"), None)

    def gate(self, name):
        workflow = self.active_workflow(name)
        if workflow:
            for node_id, node in workflow.get("status", {}).get("nodes", {}).items():
                if node.get("type") == "Suspend" and node.get("phase") == "Running":
                    return workflow["metadata"]["name"], node_id
        return None

    def approval(self, gate, decision, *, check=True):
        workflow, node = gate
        selector = f"id={node},phase=Running"
        self.argo("node", "set", workflow, "--node-field-selector", selector,
                  "--output-parameter", f"approval={decision}", "--phase", "Succeeded", check=check)

    def argo(self, *args, check=True):
        return self.kubectl("-n", WORKFLOWS, "exec", "deployment/argo-workflows-server",
                            "--", "argo", "-n", WORKFLOWS, *args, check=check)

    def new(self, name, *, workflow="iacstack", cidr=BASELINE, mode="run", **spec):
        self.control(name, mode)
        self.apply({
            "apiVersion": "iacstack.io/v1beta1", "kind": "IaCStack",
            "metadata": {"name": name, "namespace": STACKS},
            "spec": {
                "sourceRef": {"repository": SOURCE, "path": "simulator"},
                "workflowRef": {"name": workflow}, "inputs": {"cidr": cidr}, **spec,
            },
        })

    def control(self, name, mode):
        self.apply(configmap(f"control-{name}", TARGET, {"mode": mode}))

    def patch(self, name, **spec):
        self.kubectl("-n", STACKS, "patch", "iacstack", name, "--type=merge",
                     "-p", json.dumps({"spec": spec}))

    def remove_stack(self, name):
        self.kubectl("-n", STACKS, "delete", "iacstack", name, "--wait=false")

    def retry(self, name, workflow):
        self.kubectl("-n", STACKS, "annotate", "iacstack", name,
                     f"iacstack.io/retry-execution={workflow}", "--overwrite")

    def remove_workflow(self, workflow):
        self.kubectl("-n", WORKFLOWS, "delete", "workflow", workflow, "--cascade=foreground", "--timeout=90s")
        self.wait(f"Pods antigos de {workflow} removidos",
                  lambda: not self.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={workflow}")["items"])

    def cidr(self, name):
        resource = self.get(TARGET, "cm", name, missing=True)
        return json.loads(resource["data"]["network.json"])["vpc"]["cidr"] if resource else None

    def controller_replicas(self, replicas):
        self.kubectl("-n", STACKS, "scale", "deployment/iacstack-controller", f"--replicas={replicas}")
        if replicas == 0:
            self.wait("controller encerrado", lambda: not self.get(
                STACKS, "pods", selector="app=iacstack-controller")["items"])
        else:
            self.kubectl("-n", STACKS, "rollout", "status", "deployment/iacstack-controller", "--timeout=180s")

    def rollout_controller(self):
        self.controller_replicas(0)
        self.controller_replicas(1)

    def workflow_log(self, workflow, message):
        result = self.kubectl("-n", WORKFLOWS, "logs", "-l", f"workflows.argoproj.io/workflow={workflow}",
                              "-c", "main", "--tail=200", "--max-log-requests=25", check=False)
        return message in result.stdout

    def config_uid(self, name):
        return self.get(TARGET, "configmap", name)["metadata"]["uid"]

    def external_change(self, name):
        self.kubectl("-n", TARGET, "patch", "configmap", name, "--type=merge",
                     "-p", json.dumps({"data": {"network.json": json.dumps({"vpc": {"cidr": EXTERNAL}})}}))

    def terminal(self, name, result, *, after=0, reason=None):
        def done():
            run = self.execution(name)
            if (run.get("sequence", 0) > after and run.get("finishedAt") and run.get("result") == result
                    and (reason is None or run.get("reason") == reason)):
                return run
            return None
        return self.wait(f"{name} -> {result} após sequência {after}", done)

    def collect(self):
        if not self.kubeconfig.exists():
            return
        disk = command("docker", "exec", f"{self.cluster}-control-plane",
                       "df", "-h", "/var/lib/containerd", check=False)
        (self.diagnostics / "kind-disk.txt").write_text(disk.stdout + disk.stderr)
        commands = {
            "stacks.yaml": ("-n", STACKS, "get", "iacstacks", "-o", "yaml"),
            "workflows.yaml": ("-n", WORKFLOWS, "get", "workflows", "-o", "yaml"),
            "pods.txt": ("-n", WORKFLOWS, "get", "pods", "-o", "wide"),
            "events.txt": ("get", "events", "-A", "--sort-by=.lastTimestamp"),
            "controller.log": ("-n", STACKS, "logs", "deployment/iacstack-controller", "--tail=1000"),
            "argo.log": ("-n", WORKFLOWS, "logs", "deployment/argo-workflows-workflow-controller", "--tail=1000"),
        }
        for filename, args in commands.items():
            result = self.kubectl("--request-timeout=15s", *args, check=False)
            (self.diagnostics / filename).write_text(result.stdout + result.stderr)
        for pod in self.get(WORKFLOWS, "pods").get("items", []):
            name = pod["metadata"]["name"]
            if "workflows.argoproj.io/workflow" in pod["metadata"].get("labels", {}):
                result = self.kubectl("--request-timeout=15s", "-n", WORKFLOWS, "logs", name, "-c", "main", check=False)
                (self.diagnostics / f"{name}.log").write_text(result.stdout + result.stderr)

    def close(self):
        if self.created and not self.args.keep_cluster:
            command("kind", "delete", "cluster", "--name", self.cluster, "--kubeconfig", self.kubeconfig,
                    capture=False)
            self.kubeconfig.unlink(missing_ok=True)
        if self.images_built:
            command("docker", "image", "rm", *self.images, check=False)


def require_cidr(lab, name, expected):
    actual = lab.cidr(name)
    require(actual == expected, f"{name}: CIDR esperado {expected!r}, obtido {actual!r}")


def review_plan(lab, workflow, *, refresh=False, expected=None):
    run = lab.get(WORKFLOWS, "workflow", workflow)
    status = run["status"]
    node = next(n for n in status["nodes"].values() if n.get("templateName") == "plan" and n.get("type") == "Pod")
    review = next(a for a in node["outputs"]["artifacts"] if a["name"] == "plan-review")
    key = review["s3"]["key"]
    lab.artifact_command("get-object", "--bucket", "iacstack-artifacts", "--key", key, "/tmp/e2e-plan-review")
    plan = lab.kubectl("-n", WORKFLOWS, "exec", "deployment/fixture-git", "--", "cat", "/tmp/e2e-plan-review").stdout
    pods = lab.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={workflow}")["items"]
    pod = next(p["metadata"]["name"] for p in pods
               if p["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-name") == node["name"])
    logs = lab.kubectl("-n", WORKFLOWS, "logs", pod, "-c", "main").stdout
    require(plan.strip() and plan.strip() in logs, "O diff completo do artifact deve estar no log de plan.")
    if refresh:
        require("Refreshing state" in logs, "Plan sem progresso de refresh no log.")
    if expected:
        require(expected in plan, f"Plan não contém {expected!r}.")
    return {p["name"]: p["value"] for p in status["outputs"]["parameters"]}


def governed(lab):
    name = "opa"
    lab.new(name, reconciliation={"driftCheckInterval": "20s"})
    first = lab.terminal(name, "Ready", reason="Verified")
    require((lab.stack(name)["status"].get("claim") or {}).get("workflow") == first["workflow"],
            "AutoApply deve usar o claim.")
    require_cidr(lab, name, BASELINE)
    review_plan(lab, first["workflow"], expected="Plan: 1 to add")
    unchanged = lab.terminal(name, "Ready", after=first["sequence"], reason="NoChanges")
    require(unchanged["trigger"] == "DriftCheck", "Era esperada uma checagem periódica.")
    lab.external_change(name)
    changed = lab.terminal(name, "Ready", after=unchanged["sequence"], reason="Verified")
    require(changed["trigger"] == "DriftCheck" and changed.get("drift"), "Não houve remediação de drift via OPA.")
    require_cidr(lab, name, BASELINE)
    lab.patch(name, inputs={"cidr": CHANGE})
    gate = lab.wait("gate da atualização", lambda: lab.gate(name))
    outputs = review_plan(lab, gate[0], refresh=True, expected="1 to change")
    require("~1" in outputs.get("plan-summary", ""), "A contagem de alterações não chegou ao Argo.")
    require_cidr(lab, name, BASELINE)
    lab.approval(gate, "Approve")
    lab.terminal(name, "Ready", after=changed["sequence"], reason="Verified")
    require_cidr(lab, name, CHANGE)
    lab.external_change(name)
    gate = lab.wait("drift com aprovação", lambda: lab.gate(name))
    require(lab.execution(name)["trigger"] == "DriftCheck", "A aprovação deveria vir de um drift check.")
    require_cidr(lab, name, EXTERNAL)
    lab.approval(gate, "Approve")
    lab.wait("drift aprovado corrigido", lambda: lab.cidr(name) == CHANGE)
    lab.patch(name, inputs={"cidr": "192.168.0.0/16"})
    lab.terminal(name, "ReconcileBlocked", reason="ExecutionBlocked")
    status = lab.stack(name)["status"]
    require(status.get("result", {}).get("reason") == "PolicyDenied", "OPA deveria negar o CIDR.")
    require_cidr(lab, name, CHANGE)

    lab.patch(name, inputs={"cidr": CHANGE, "name_suffix": "-replacement"})
    replacement = lab.terminal(name, "ReconcileBlocked", after=status["execution"]["sequence"])
    outputs = review_plan(lab, replacement["workflow"], refresh=True, expected="must be replaced")
    require("1 replacements" in outputs.get("plan-summary", ""), "Substituição ausente no resumo.")
    require_cidr(lab, name, CHANGE)
    require_cidr(lab, name + "-replacement", None)


def independent(lab):
    name = "independent"
    lab.new(name, workflow="iacstack-independent",
            reconciliation={"driftCheckInterval": "12s"})
    initial = lab.terminal(name, "Ready", reason="Verified")
    require_cidr(lab, name, BASELINE)
    require(not lab.stack(name)["status"].get("claim"), "Integração sem handshake publicou claim.")
    lab.external_change(name)
    run = lab.terminal(name, "Ready", after=initial["sequence"], reason="Verified")
    require(run["trigger"] == "DriftCheck" and run.get("drift"), "O workflow independente não reportou drift.")
    require_cidr(lab, name, BASELINE)
    lab.patch(name, inputs={"cidr": "192.168.0.0/16"}, reconciliation={"driftCheckInterval": None})
    lab.terminal(name, "Ready", after=run["sequence"], reason="Verified")
    require_cidr(lab, name, "192.168.0.0/16")

    lab.new("with-claim", workflow="iacstack-claim")
    run = lab.terminal("with-claim", "Ready", reason="Verified")
    require(lab.stack("with-claim")["status"].get("claim", {}).get("workflow") == run["workflow"],
            "O workflow independente com handshake não obteve claim.")
    require_cidr(lab, "with-claim", BASELINE)


def approvals(lab):
    lab.new("reject", cidr=CHANGE)
    gate = lab.wait("gate para rejeitar", lambda: lab.gate("reject"))
    lab.approval(gate, "Reject")
    lab.terminal("reject", "ReconcileBlocked")
    require(lab.stack("reject")["status"]["result"]["reason"] == "ApprovalRejected", "Rejeição não refletida.")
    require_cidr(lab, "reject", None)

    lab.new("expiry", cidr=CHANGE, workflow="iacstack-expiry")
    lab.wait("gate com expiração", lambda: lab.gate("expiry"))
    lab.terminal("expiry", "ReconcileBlocked")
    require(lab.stack("expiry")["status"]["result"]["reason"] == "ApprovalRejected", "Expiração deveria rejeitar.")
    require_cidr(lab, "expiry", None)

    lab.new("stale", cidr=CHANGE)
    stale = lab.wait("gate da revisão antiga", lambda: lab.gate("stale"))
    lab.patch("stale", inputs={"cidr": "10.83.0.0/16"})
    current = lab.wait("gate de uma execução nova",
                       lambda: (gate := lab.gate("stale")) and gate[0] != stale[0] and gate)
    lab.approval(stale, "Approve", check=False)
    require_cidr(lab, "stale", None)
    lab.approval(current, "Approve")
    lab.terminal("stale", "Ready", reason="Verified")
    require_cidr(lab, "stale", "10.83.0.0/16")


def dependencies(lab):
    lab.new("parent")
    lab.new("child", cidr=CHANGE, dependsOn=[{"name": "parent"}])
    gate = lab.wait("gate da stack dependente", lambda: lab.gate("child"))
    lab.patch("parent", inputs={"cidr": "192.168.0.0/16"})
    cancelled = lab.terminal("child", "ReconcileBlocked", reason="Cancelled")
    require(cancelled["workflow"] == gate[0], "A tentativa aguardando aprovação deveria ser cancelada.")
    require_cidr(lab, "child", None)
    lab.patch("parent", inputs={"cidr": BASELINE})
    next_gate = lab.wait("retomada da dependência",
                         lambda: (now := lab.gate("child")) and now[0] != gate[0] and now)
    require(lab.execution("child")["trigger"] == "DependencyReady", "A dependência não causou a retomada.")
    lab.approval(next_gate, "Approve")
    lab.terminal("child", "Ready", after=cancelled["sequence"])
    require_cidr(lab, "child", CHANGE)


def retries(lab):
    name = "retries"
    lab.new(name, workflow="iacstack-independent", mode="fail", reconciliation={
        "driftCheckInterval": "5s", "retryPolicy": {"strategy": "Fixed", "interval": "5s", "maxRetries": 3},
    })
    lab.wait("orçamento de retry esgotado", lambda: lab.reason(name) == "RetriesExhausted")
    last = lab.execution(name)
    require(last["sequence"] == 4 and last["attempt"] == 3, "Uma execução inicial mais três retries eram esperados.")
    lab.kubectl("-n", STACKS, "rollout", "restart", "deployment/iacstack-controller")
    lab.kubectl("-n", STACKS, "rollout", "status", "deployment/iacstack-controller", "--timeout=180s")
    time.sleep(8)
    require(len(lab.workflows(name)) == 4, "Drift ou reinício abriu nova execução após esgotamento.")
    require_cidr(lab, name, None)
    lab.control(name, "run")
    lab.retry(name, last["workflow"])
    applied = lab.terminal(name, "Ready", after=4)
    require(applied["sequence"] == 5 and applied["trigger"] == "ManualRetry", "O retry manual não abriu a tentativa esperada.")
    lab.retry(name, last["workflow"])
    lab.terminal(name, "Ready", after=5, reason="NoChanges")
    require(all(w["metadata"]["name"] != last["workflow"] or w["status"]["phase"] == "Failed"
                for w in lab.workflows(name)), "A execução antiga deve continuar encerrada.")
    require(lab.execution(name)["trigger"] == "DriftCheck", "A anotação antiga disparou nova tentativa.")
    require_cidr(lab, name, BASELINE)


def disappearance(lab):
    lab.new("missing-before", cidr=CHANGE, reconciliation={
        "retryPolicy": {"strategy": "Fixed", "interval": "5s", "maxRetries": 1},
    })
    gate = lab.wait("gate anterior ao claim", lambda: lab.gate("missing-before"))
    lab.remove_workflow(gate[0])
    retry = lab.wait("nova tentativa depois da remoção",
                     lambda: (now := lab.gate("missing-before")) and now[0] != gate[0] and now)
    require(lab.execution("missing-before")["trigger"] == "Retry", "Perda anterior ao claim deveria consumir retry.")
    require_cidr(lab, "missing-before", None)
    lab.approval(retry, "Approve")
    lab.terminal("missing-before", "Ready")
    require_cidr(lab, "missing-before", CHANGE)

    for name, alias in (("missing-claimed", "iacstack-claim"), ("missing-unguarded", "iacstack-independent")):
        lab.new(name, workflow=alias, mode="hold", reconciliation={
            "retryPolicy": {"strategy": "Fixed", "interval": "5s", "maxRetries": 1},
        })
        workflow = lab.wait("mutação em andamento", lambda: next((
            w for w in lab.workflows(name)
            if any(n.get("templateName") == "mutate" and n.get("phase") == "Running"
                   for n in w.get("status", {}).get("nodes", {}).values())
        ), None))
        if alias == "iacstack-claim":
            lab.wait("claim registrado", lambda: (lab.stack(name)["status"].get("claim") or {}).get("workflow"))
        old = workflow["metadata"]["name"]
        # Without a claim, force actual loss of observation across restart.
        # After a claim, Argo can publish a terminal error before deletion.
        unguarded = alias == "iacstack-independent"
        if unguarded:
            lab.controller_replicas(0)
        try:
            lab.remove_workflow(old)
        finally:
            if unguarded:
                lab.controller_replicas(1)
        expected = {"ExecutionMissing"} if unguarded else {"ExecutionMissing", "OutcomeUncertain"}
        lab.wait("execução ausente ou incerta", lambda: lab.reason(name) in expected)
        time.sleep(7)
        reason = lab.reason(name)
        run = lab.execution(name)
        uid = workflow["metadata"]["uid"]
        require(reason in expected and not lab.workflows(name) and run["workflow"] == old
                and run["workflowUID"] == uid and not run.get("finishedAt"), "Perda de identidade ou replay.")
        view = json.loads(lab.cli("status", name, "-n", STACKS, "-o", "json"))["execution"]
        for record in (run, view):
            require(record.get("closure") == "Unknown" and record.get("retryEligible") is False
                    and record.get("retryBlockedReason") == reason, "Encerramento não comprovado na API ou CLI.")
        try:
            lab.cli("retry", name, "-n", STACKS, "--execution-uid", uid)
        except RuntimeError as error:
            require(f"retry unavailable ({reason})" in str(error), "Recusa do retry por motivo incorreto.")
        else:
            raise AssertionError("Retry delegado aceito sem encerramento comprovado.")
        require(not lab.get(STACKS, "iacstackretryrequests.iacstack.io", f"retry-{old}", missing=True),
                "O cliente criou um pedido para uma tentativa incerta.")
        require_cidr(lab, name, None)
        print(f"Perda observada em {name}: {reason}, closure=Unknown, retryEligible=false", flush=True)
        if reason == "OutcomeUncertain":
            lab.retry(name, old)
            lab.rollout_controller()
            time.sleep(7)
            require(lab.reason(name) == reason and not lab.workflows(name) and lab.execution(name)["workflowUID"] == uid,
                    "A anotação administrativa contornou OutcomeUncertain.")
            require_cidr(lab, name, None)
            continue
        # Legacy administrative acknowledgement only after foreground deletion,
        # pod disappearance and inspection of the held, unchanged local target.
        lab.control(name, "run")
        lab.retry(name, old)
        updated = lab.terminal(name, "Ready", after=1)
        require(updated["trigger"] == "ManualRetry", "A recuperação deveria usar a tentativa manual.")
        require_cidr(lab, name, BASELINE)


def deletion(lab):
    lab.new("retain")
    lab.new("destroy", lifecycle={"deletionPolicy": "Destroy"})
    lab.new("explicit-destroy")
    for name in ("retain", "destroy", "explicit-destroy"):
        lab.terminal(name, "Ready")
    lab.remove_stack("retain")
    lab.wait("finalizer de Retain removido", lambda: lab.stack("retain") is None)
    require_cidr(lab, "retain", BASELINE)

    lab.patch("explicit-destroy", lifecycle={"destroy": True})
    gate = lab.wait("gate de destroy explícito", lambda: lab.gate("explicit-destroy"))
    lab.approval(gate, "Approve")
    lab.terminal("explicit-destroy", "Destroyed")
    require_cidr(lab, "explicit-destroy", None)

    lab.remove_stack("destroy")
    gate = lab.wait("gate de teardown", lambda: lab.gate("destroy"))
    lab.approval(gate, "Reject")
    blocked = lab.terminal("destroy", "ReconcileBlocked")
    require(lab.stack("destroy")["metadata"]["finalizers"], "Finalizer deve proteger o teardown rejeitado.")
    require_cidr(lab, "destroy", BASELINE)
    lab.retry("destroy", blocked["workflow"])
    gate = lab.wait("retry do teardown", lambda: lab.gate("destroy"))
    require(gate[0] != blocked["workflow"], "O retry deve criar um workflow novo.")
    lab.approval(gate, "Approve")
    lab.wait("teardown verificado e CR removido", lambda: lab.stack("destroy") is None)
    require_cidr(lab, "destroy", None)


def suspended_deletion(lab):
    name = "suspended-delete"
    lab.new(name, lifecycle={"deletionPolicy": "Destroy"})
    lab.terminal(name, "Ready")
    lab.patch(name, suspend=True)
    lab.wait("stack suspensa", lambda: lab.reason(name) == "Suspended")
    lab.remove_stack(name)
    original = lab.wait("snapshot de exclusão persistido",
                        lambda: lab.stack(name)["status"].get("deletionIntent"))
    lab.patch(name, suspend=False, inputs={"cidr": CHANGE})
    lab.wait("mudança de alvo bloqueada", lambda: lab.reason(name) == "InvalidIntent")
    require(lab.stack(name)["status"]["deletionIntent"] == original,
            "Uma edição do alvo modificou o snapshot de exclusão.")
    require_cidr(lab, name, BASELINE)
    lab.patch(name, inputs={"cidr": BASELINE})
    gate = lab.wait("gate de teardown depois de restaurar o alvo", lambda: lab.gate(name))
    snapshot = lab.stack(name)["status"]["deletionIntent"]
    require(snapshot == {**original, "generation": lab.stack(name)["metadata"]["generation"]},
            "O snapshot deve atualizar somente a geração para o claim.")
    lab.approval(gate, "Approve")
    lab.wait("teardown após retirar a suspensão", lambda: lab.stack(name) is None)
    require_cidr(lab, name, None)


def concurrency(lab):
    names = ("parallel-a", "parallel-b", "parallel-c")
    for name in names:
        lab.new(name, workflow="iacstack-claim", mode="hold")
    for name in names:
        lab.wait(f"claim em paralelo para {name}", lambda: (lab.stack(name)["status"].get("claim") or {}).get("workflow"))
    selected = names[0]
    for cidr in ("10.84.0.0/16", "10.85.0.0/16", CHANGE):
        lab.patch(selected, inputs={"cidr": cidr})
        require(len(lab.workflows(selected)) == 1, "Uma segunda execução iniciou com o claim ativo.")
    for name in names:
        require_cidr(lab, name, None)
        lab.control(name, "run")
    lab.terminal(selected, "Ready", after=1)
    require(len(lab.workflows(selected)) == 2, "As mudanças intermediárias deveriam convergir em uma tentativa.")
    require_cidr(lab, selected, CHANGE)
    for name in names[1:]:
        lab.terminal(name, "Ready")
        require_cidr(lab, name, BASELINE)


def approved_stale(lab):
    name = "approved-stale"
    lab.new(name, cidr=CHANGE, mode="preclaim")
    gate = lab.wait("gate da intenção antiga", lambda: lab.gate(name))
    lab.approval(gate, "Approve")
    lab.wait("executor pausado entre aprovação e claim",
             lambda: lab.workflow_log(gate[0], "E2E_BEFORE_CLAIM"))
    # A CLI precisa rejeitar pela geração da API mesmo com a autorização antiga persistida.
    lab.wait("autorização publicada", lambda: lab.execution(name).get("authorization"))
    lab.controller_replicas(0)
    try:
        lab.patch(name, inputs={"cidr": "10.83.0.0/16"})
        lab.control(name, "run")

        def invalidated():
            run = lab.get(WORKFLOWS, "workflow", gate[0])["status"]
            if run.get("phase") not in ("Succeeded", "Failed", "Error"):
                return None
            outputs = {p["name"]: p.get("value") for p in run.get("outputs", {}).get("parameters", [])}
            return json.loads(outputs.get("execution-result") or "{}")

        result = lab.wait("resultado tipado do claim recusado", invalidated)
        require(result.get("outcome") == "Cancelled" and result.get("reason") == "ClaimUnavailable",
                f"Resultado inesperado da tentativa obsoleta: {result}")
        require_cidr(lab, name, None)
        require(not lab.stack(name)["status"].get("claim"), "A tentativa obsoleta obteve claim.")
    finally:
        lab.controller_replicas(1)
    current = lab.wait("gate da nova intenção",
                       lambda: (now := lab.gate(name)) and now[0] != gate[0] and now)
    require_cidr(lab, name, None)
    lab.approval(current, "Approve")
    lab.terminal(name, "Ready", after=1)
    require_cidr(lab, name, "10.83.0.0/16")


def restart_active(lab):
    waiting, applying = "restart-waiting", "restart-applying"
    lab.new(waiting, cidr=CHANGE)
    lab.new(applying, workflow="iacstack-claim", mode="hold")
    gate = lab.wait("gate antes do reinício", lambda: lab.gate(waiting))
    claim = lab.wait("claim antes do reinício", lambda: lab.stack(applying)["status"].get("claim"))
    lab.rollout_controller()
    lab.wait("mesmo gate após reinício", lambda: lab.gate(waiting) == gate)
    lab.wait("mesma execução em Applying", lambda: lab.execution(applying).get("phase") == "Applying")
    require(lab.stack(applying)["status"].get("claim") == claim, "Claim mudou durante o reinício.")
    for name in (waiting, applying):
        require(len(lab.workflows(name)) == 1, f"{name} disparou outra tentativa após o reinício.")
        require_cidr(lab, name, None)
    lab.control(applying, "run")
    lab.approval(gate, "Approve")
    require(lab.terminal(waiting, "Ready")["workflow"] == gate[0], "O workflow do gate mudou.")
    require(lab.terminal(applying, "Ready")["workflow"] == claim["workflow"], "O workflow com claim mudou.")
    require_cidr(lab, waiting, CHANGE)
    require_cidr(lab, applying, BASELINE)


def changed_target(lab):
    name = "changed-target"
    lab.new(name)
    first = lab.terminal(name, "Ready")
    lab.patch(name, inputs={"cidr": CHANGE})
    gate = lab.wait("plan anterior à mudança externa", lambda: lab.gate(name))
    lab.external_change(name)
    lab.approval(gate, "Approve")
    run = lab.terminal(name, "Failed", after=first["sequence"])
    require(run["workflow"] == gate[0], "A falha deve pertencer ao plano aprovado.")
    require(lab.workflow_log(gate[0], "O destino ou o state mudou desde o plan."),
            "O apply não reportou a divergência na revalidação.")
    require(not lab.stack(name)["status"].get("claim"), "O apply obteve claim após a mudança externa.")
    require_cidr(lab, name, EXTERNAL)


def partial_apply(lab):
    name = "partial-apply"
    second = f"{name}-second"
    lab.apply(configmap(second, TARGET, {"owner": "blocker"}))
    blocker = lab.config_uid(second)
    lab.new(name, workflow="iacstack-independent", inputs={"cidr": BASELINE, "second": "true"})
    failed = lab.terminal(name, "Failed")
    require_cidr(lab, name, BASELINE)
    original = lab.config_uid(name)
    require(lab.config_uid(second) == blocker, "O apply sobrescreveu o recurso em conflito.")

    lab.kubectl("-n", TARGET, "delete", "configmap", second, "--wait=true")
    lab.retry(name, failed["workflow"])
    ready = lab.terminal(name, "Ready", after=failed["sequence"])
    require(ready["trigger"] == "ManualRetry", "A falha parcial não retomou pelo retry manual.")
    require(lab.config_uid(name) == original, "O retry recriou o recurso gravado na execução anterior.")
    require(lab.get(TARGET, "configmap", second)["data"]["owner"] == "opentofu",
            "O segundo recurso não convergiu.")


def brownfield(lab):
    name = "brownfield"
    legacy_apply = """work=$(mktemp -d)
cp /fixture/main.tf "$work/main.tf"
cd "$work"
"$IACSTACK_E2E_ENGINE" init -input=false -no-color -backend-config=namespace=e2e-state "-backend-config=secret_suffix=$TF_VAR_slot"
"$IACSTACK_E2E_ENGINE" apply -input=false -no-color -auto-approve"""
    # Job fora do IaCStack, usando a mesma fonte, variáveis e chave de state.
    lab.apply({
        "apiVersion": "batch/v1", "kind": "Job",
        "metadata": {"name": "legacy-apply", "namespace": WORKFLOWS},
        "spec": {
            "backoffLimit": 0, "activeDeadlineSeconds": 240,
            "template": {"spec": {
                "restartPolicy": "Never", "serviceAccountName": "iacstack-executor",
                "volumes": [{"name": "source", "configMap": {"name": "e2e-fixture"}}],
                "containers": [{
                    "name": "main", "image": lab.runner_image, "imagePullPolicy": "IfNotPresent",
                    "command": ["bash", "-euc"],
                    "args": [legacy_apply],
                    "env": [{"name": "IACSTACK_E2E_ENGINE", "value": lab.args.engine},
                            {"name": "TF_VAR_slot", "value": name}, {"name": "TF_VAR_namespace", "value": TARGET},
                            {"name": "TF_VAR_cidr", "value": BASELINE}],
                    "volumeMounts": [{"name": "source", "mountPath": "/fixture", "readOnly": True}],
                }],
            }},
        },
    })
    lab.kubectl("-n", WORKFLOWS, "wait", "--for=condition=Complete", "job/legacy-apply", "--timeout=240s")
    require(not lab.workflows(name), "O IaCStack não deve participar do apply legado.")
    require_cidr(lab, name, BASELINE)
    uid = lab.config_uid(name)

    lab.new(name, workflow="iacstack-independent")
    ready = lab.terminal(name, "Ready", reason="NoChanges")
    require(ready["sequence"] == 1 and lab.config_uid(name) == uid,
            "A adoção não preservou a identidade do recurso existente.")
    require_cidr(lab, name, BASELINE)


def quickstart(lab):
    stack = yaml.safe_load((QUICKSTART / "stack.yaml").read_text())
    stack["apiVersion"] = "iacstack.io/v1beta1"
    name = stack["metadata"]["name"]
    lab.apply(stack)
    first = lab.terminal(name, "Ready", reason="Verified")
    initial = lab.get("iacstack-quickstart", "cm", name)["data"]["message"]
    require(initial == stack["spec"]["inputs"]["message"], "A primeira execução não aplicou a mensagem declarada.")

    original_config = lab.chart_config()
    lab.install_chart("--skip-crds", "--set", "controller.workers=3")
    require(lab.chart_config() != original_config, "O upgrade não substituiu a configuração imutável.")

    updated = "Reconciled by IaCStack"
    lab.patch(name, inputs={"message": updated})
    run = lab.terminal(name, "Ready", after=first["sequence"], reason="Verified")
    actual = lab.get("iacstack-quickstart", "cm", name)["data"]["message"]
    require(actual == updated, "A reconciliação não atualizou a mensagem do ConfigMap.")

    lab.helm("rollback", "iacstack-controller", "1", "--wait", "--timeout", "4m")
    require(lab.chart_config() == original_config, "O rollback não restaurou a configuração.")
    require(lab.execution(name)["workflow"] == run["workflow"], "O rollback alterou a tentativa da stack.")

    lab.patch(name, reconciliation={"driftCheckInterval": "30s"})
    baseline = lab.terminal(name, "Ready", after=run["sequence"])
    namespace = "iacstack-quickstart"
    external = "changed out of band"
    lab.kubectl("-n", namespace, "patch", "cm", name, "--type=merge",
                "-p", json.dumps({"data": {"message": external}}))
    require(lab.get(namespace, "cm", name)["data"]["message"] == external,
            "O teste não alterou o ConfigMap fora do workflow.")
    repaired = lab.terminal(name, "Ready", after=baseline["sequence"], reason="Verified")
    require(repaired["trigger"] == "DriftCheck" and repaired["workflow"] != baseline["workflow"],
            "O ConfigMap não foi reconciliado por uma checagem periódica.")
    require(lab.get(namespace, "cm", name)["data"]["message"] == updated
            and lab.stack(name)["spec"]["inputs"]["message"] == updated,
            "O drift não foi corrigido para o valor declarado.")
    lab.patch(name, reconciliation={"driftCheckInterval": None})


def managed_approval(lab):
    def role(namespace, name, rules, subjects):
        lab.apply({"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
                   "metadata": {"name": name, "namespace": namespace}, "rules": rules},
                  {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
                   "metadata": {"name": name, "namespace": namespace},
                   "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": name},
                   "subjects": [{"kind": "ServiceAccount", "name": x, "namespace": STACKS} for x in subjects]})

    for who in ("reviewer", "reader", "outsider"):
        lab.kubectl("-n", STACKS, "create", "serviceaccount", who)
    role(WORKFLOWS, "managed-review", [
        {"apiGroups": ["argoproj.io"], "resources": ["workflows"], "verbs": ["get"]},
        {"apiGroups": [""], "resources": ["configmaps"], "resourceNames": ["iacstack-managed-artifacts"], "verbs": ["get"]},
    ], ["reviewer", "reader"])
    role(STACKS, "managed-decision", [{"apiGroups": ["iacstack.io"], "resources": ["iacstackapprovals"],
                                      "verbs": ["create"]}], ["reviewer"])
    def as_user(who):
        return f"--as=system:serviceaccount:{STACKS}:{who}"

    def explain(name):
        stack = lab.stack(name) or {}
        workflow = lab.active_workflow(name) or {}
        print("Managed test diagnostics:", name, lab.reason(name), lab.execution(name).get("reason"), flush=True)
        nodes = workflow.get("status", {}).get("nodes", {})
        for ident, node in nodes.items():
            print("node", ident, node.get("displayName"), node.get("phase"), node.get("message", ""), flush=True)
        if stack.get("status", {}).get("result"):
            print("result", stack["status"]["result"], flush=True)
        for pod in lab.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={workflow.get('metadata', {}).get('name', 'missing')}")["items"]:
            node_id = pod["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-id")
            if nodes.get(node_id, {}).get("phase") in ("Failed", "Error") or pod.get("status", {}).get("phase") == "Failed":
                for container in ("main", "wait"):
                    log = lab.kubectl("-n", WORKFLOWS, "logs", pod["metadata"]["name"], "-c", container, "--tail=20", check=False)
                    print(container, log.stdout or log.stderr, flush=True)

    def expect(name, phase, reason=None):
        def probe():
            attempt = lab.execution(name)
            if not attempt.get("finishedAt"):
                return None
            if attempt.get("result") != phase or (reason and attempt.get("reason") != reason):
                explain(name)
                raise AssertionError(f"{name} ended in {attempt.get('result')}, expected {phase}")
            return attempt
        try:
            return lab.wait(f"{name} -> {phase}", probe)
        except AssertionError:
            explain(name)
            raise

    def start(recipe, message=None, variant="managed"):
        obj = yaml.safe_load((lab.diagnostics / variant / f"compose-{recipe}.yaml").read_text())
        if message:
            obj["spec"]["inputs"]["message"] = message
        lab.apply(obj)
        return obj["metadata"]["name"]

    def wait_gate(name):
        def probe():
            run = lab.execution(name)
            return run if run.get("approval", {}).get("pending") and run.get("approvalState") == "Pending" else None
        return lab.wait(f"managed gate on {name}", probe)

    def decision(name, gate, verdict, plan=None):
        return {"apiVersion": "iacstack.io/v1beta1", "kind": "IaCStackApproval",
                "metadata": {"name": gate["recordName"], "namespace": STACKS},
                "spec": {"stack": name, "stackUID": lab.stack(name)["metadata"]["uid"],
                         "workflowUID": gate["workflowUID"], "nodeID": gate["nodeID"],
                         "planID": plan or gate["planID"], "decision": verdict,
                         "fields": {"chg": "CHG00042"} if verdict == "Approve" else {}}}

    name = start("manual")
    gate = wait_gate(name)["approval"]
    denied = lab.kubectl(as_user("reader"), "create", "-f", "-",
                         data=yaml.safe_dump(decision(name, gate, "Approve")), check=False)
    require(denied.returncode and "Forbidden" in denied.stderr, "read-only user submitted a decision")
    require(lab.kubectl(as_user("reviewer"), "auth", "can-i", "patch", "workflows.argoproj.io", "-n", WORKFLOWS,
                        check=False).stdout.strip() == "no", "reviewer can patch Argo workflows")
    require(lab.kubectl(as_user("reviewer"), "auth", "can-i", "get", "secrets", "-n", WORKFLOWS,
                        check=False).stdout.strip() == "no", "reviewer can read storage credentials")

    wrong = "0" * 64 if gate["planID"] != "0" * 64 else "1" * 64
    lab.kubectl(as_user("reviewer"), "create", "-f", "-", data=yaml.safe_dump(decision(name, gate, "Approve", wrong)))
    lab.wait("wrong plan rejected", lambda: lab.execution(name).get("approvalState") == "InvalidDecision")
    require(not lab.get("iacstack-quickstart", "cm", name, missing=True), "wrong plan was applied")
    lab.kubectl("-n", STACKS, "delete", "iacstackapproval", gate["recordName"])

    pods = lab.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={gate['workflow']}")["items"]
    plan_pod = next(p["metadata"]["name"] for p in pods
                    if p["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-id") == gate["artifactNodeID"])
    lab.kubectl("-n", WORKFLOWS, "delete", "pod", plan_pod, "--wait=true")
    forward = subprocess.Popen(["kubectl", "--kubeconfig", str(lab.kubeconfig), "-n", WORKFLOWS,
                                "port-forward", "service/argo-workflows-server", ":2746"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        require(select.select([forward.stdout], [], [], 20)[0], "Argo port-forward did not become ready")
        addr = forward.stdout.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", addr)
        require(port, "Argo port-forward has no localhost address")
        endpoint = (f"https://127.0.0.1:{port[1]}/artifact-files/{WORKFLOWS}/workflows/"
                    f"{gate['workflow']}/{gate['artifactNodeID']}/outputs/{gate['artifact']}")
        for identity, expected in (("reader", True), ("outsider", False)):
            token = lab.kubectl("-n", STACKS, "create", "token", identity, "--duration=10m").stdout.strip()
            result = subprocess.run(["curl", "-kfsS", "--max-time", "20", "-H", "@-", endpoint],
                                    input=f"Authorization: Bearer {token}\n", text=True, capture_output=True, timeout=25)
            require((result.returncode == 0) == expected, f"unexpected artifact access for {identity}: {result.stderr}")
            if expected:
                require("kubernetes_config_map_v1.example" in result.stdout, "artifact is not the planned ConfigMap diff")
    finally:
        forward.terminate()
        forward.wait(timeout=10)
    lab.kubectl(as_user("reviewer"), "create", "-f", "-", data=yaml.safe_dump(decision(name, gate, "Approve")))
    expect(name, "Ready", reason="Verified")
    require(lab.get("iacstack-quickstart", "cm", name), "approved plan did not apply")

    names = [start(recipe) for recipe in ("direct", "checkov", "combined")]
    for direct in names:
        expect(direct, "Ready", reason="Verified")
        require(not lab.execution(direct).get("approval"), "unnecessary human gate")
    opa = start("opa", "review-me")
    opa_gate = wait_gate(opa)["approval"]
    lab.apply({"apiVersion": "iacstack.io/v1beta1", "kind": "IaCStackReconcileRequest",
               "metadata": {"name": opa, "namespace": STACKS},
               "spec": {"stackUID": lab.stack(opa)["metadata"]["uid"], "sequence": 1}})
    view = stack_status_cli(lab, opa)
    require(view["state"] == "approval" and view["execution"]["approvalState"] == "Pending" and
            view["request"]["state"] == "WaitingForExecution" and
            view["request"]["waitingFor"]["uid"] == opa_gate["workflowUID"] and
            "lastReconcileRequest" not in view, "New request changed or bypassed managed approval.")
    lab.kubectl(as_user("reviewer"), "create", "-f", "-", data=yaml.safe_dump(decision(opa, opa_gate, "Reject")))
    expect(opa, "ReconcileBlocked")
    view = stack_status_cli(lab, opa)
    require(view["state"] == "blocked" and view["request"]["state"] == "Pending" and
            "waitingFor" not in view["request"], "Rejected attempt still appears active.")
    require(not lab.get("iacstack-quickstart", "cm", opa, missing=True), "rejected plan was applied")
    # OPA denial must not open a gate or replace an already applied ConfigMap.
    combo = "compose-combined"
    first = lab.execution(combo)["sequence"]
    lab.patch(combo, inputs={"message": "deny-me"})
    lab.terminal(combo, "ReconcileBlocked", after=first)
    require(not lab.execution(combo).get("approval"), "OPA denial opened a gate")
    require(lab.get("iacstack-quickstart", "cm", combo)["data"]["message"] != "deny-me",
            "OPA denied change was applied")
    # The unmodified lab uses native Argo approval. Exercise both decisions.
    native = start("native")
    previous = lab.wait("native gate", lambda: lab.gate(native))
    lab.approval(previous, "Reject")
    denied = expect(native, "ReconcileBlocked")
    require(not lab.get("iacstack-quickstart", "cm", native, missing=True), "native reject changed the target")
    lab.patch(native, inputs={"message": "native approved"})
    gate = lab.wait("new native gate", lambda: (g := lab.gate(native)) and g[0] != previous[0] and g)
    require(not lab.execution(native).get("approval"), "native gate became managed")
    lab.approval(gate, "Approve")
    lab.terminal(native, "Ready", after=denied["sequence"], reason="Verified")
    expire = start("expire", variant="expiry")
    expired_gate = wait_gate(expire)["approval"]
    expect(expire, "ReconcileBlocked")
    lab.kubectl(as_user("reviewer"), "create", "-f", "-", data=yaml.safe_dump(decision(expire, expired_gate, "Approve")))
    require(not lab.get("iacstack-quickstart", "cm", expire, missing=True), "expired plan was applied")


def html_report(lab):
    """Verify optional HTML on a real workflow and retrieve it without a Plan pod."""
    marker = f"html-plan-private-test-value-{uuid.uuid4().hex}"
    for recipe, enabled in (("html-report", True), ("no-html-report", False)):
        name = f"compose-{recipe}"
        obj = yaml.safe_load((lab.diagnostics / recipe / f"{name}.yaml").read_text())
        obj["spec"]["inputs"]["message"] = marker
        lab.apply(obj)
        lab.wait(f"{name} applied", lambda: lab.execution(name).get("finishedAt"))
        attempt = lab.execution(name)
        require(attempt.get("result") == "Ready" and attempt.get("reason") == "Verified",
                f"{name} did not apply: {attempt.get('result')}, {attempt.get('reason')}")
        cm = lab.get("iacstack-quickstart", "cm", name)
        require(cm.get("data", {}).get("message") == marker, "test value was not really applied")

        workflow = lab.active_workflow(name)
        nodes = workflow["status"]["nodes"]
        plan_nodes = [(ident, node) for ident, node in nodes.items()
                      if node.get("type") == "Pod" and node.get("displayName") == "plan"]
        require(len(plan_nodes) == 1, f"expected exactly one Plan pod node for {name}")
        node_id, node = plan_nodes[0]
        artifacts = [item for item in node.get("outputs", {}).get("artifacts", []) if item["name"] == "plan-review"]
        require(len(artifacts) == int(enabled), f"unexpected HTML artifact declaration for {name}")
        if not enabled:
            continue
        pods = lab.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={workflow['metadata']['name']}")["items"]
        pod = next(p["metadata"]["name"] for p in pods
                   if p["metadata"].get("annotations", {}).get("workflows.argoproj.io/node-id") == node_id)
        lab.kubectl("-n", WORKFLOWS, "delete", "pod", pod, "--wait=true")
        require(not lab.get(WORKFLOWS, "pod", pod, missing=True), "Plan pod was not deleted")

        identity = "html-report-reader"
        lab.kubectl("-n", STACKS, "create", "serviceaccount", identity)
        lab.apply({"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
                   "metadata": {"name": identity, "namespace": WORKFLOWS},
                   "rules": [{"apiGroups": ["argoproj.io"], "resources": ["workflows"], "verbs": ["get"]},
                             {"apiGroups": [""], "resources": ["configmaps"], "verbs": ["get"],
                              "resourceNames": ["iacstack-managed-artifacts"]}]},
                  {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
                   "metadata": {"name": identity, "namespace": WORKFLOWS},
                   "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": identity},
                   "subjects": [{"kind": "ServiceAccount", "name": identity, "namespace": STACKS}]})
        token = lab.kubectl("-n", STACKS, "create", "token", identity, "--duration=10m").stdout.strip()
        with subprocess.Popen(["kubectl", "--kubeconfig", str(lab.kubeconfig), "-n", WORKFLOWS,
                               "port-forward", "service/argo-workflows-server", ":2746"],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as forward:
            try:
                require(select.select([forward.stdout], [], [], 20)[0], "Argo port-forward did not become ready")
                port = re.search(r"127\.0\.0\.1:(\d+)", forward.stdout.readline())
                require(port, "Argo port-forward has no localhost address")
                endpoint = (f"https://127.0.0.1:{port[1]}/artifact-files/{WORKFLOWS}/workflows/"
                            f"{workflow['metadata']['name']}/{node_id}/outputs/plan-review")
                result = subprocess.run(["curl", "-kfsS", "--max-time", "20", "-H", "@-", endpoint],
                                        input=f"Authorization: Bearer {token}\n", text=True,
                                        capture_output=True, timeout=25)
                require(result.returncode == 0, f"could not download the HTML artifact: {result.stderr}")
                body = result.stdout
                require(body.lower().lstrip().startswith("<!doctype html>") and "</html>" in body,
                        "the artifact is not a standalone HTML document")
                require("<h1>Plan review</h1>" in body and "<span>1 create</span>" in body
                        and "<code>kubernetes_config_map_v1.example</code>" in body,
                        "the HTML does not summarize the planned ConfigMap creation")
                require(marker not in body, "raw plan value leaked into the HTML artifact")
            finally:
                forward.terminate()
                forward.wait(timeout=10)


def s3_state(lab):
    """Exercise a direct and a governed recipe against real S3 API requests in Moto."""
    bucket = "iacstack-state-e2e"
    names = ("compose-s3-direct", "compose-s3-governed")

    def await_apply(name, previous=0):
        def probe():
            run = lab.execution(name)
            if run.get("sequence", 0) <= previous or not run.get("finishedAt"):
                return None
            if run.get("result") != "Ready" or run.get("reason") != "Verified":
                workflow = lab.active_workflow(name) or {}
                nodes = workflow.get("status", {}).get("nodes", {})
                failed = [(node.get("displayName"), node.get("message")) for node in nodes.values()
                          if node.get("phase") in ("Error", "Failed")]
                raise AssertionError(f"{name} did not apply: {run.get('result')}, {run.get('reason')}, {failed}")
            return run
        return lab.wait(f"S3 state apply for {name}", probe)

    for name in names:
        obj = yaml.safe_load((lab.diagnostics / "s3-state" / f"{name}.yaml").read_text())
        lab.apply(obj)
    for name in names:
        await_apply(name)
        require(lab.get("iacstack-quickstart", "cm", name), f"missing resource for {name}")

    def state_version(name):
        obj = json.loads(lab.artifact_command("head-object", "--bucket", bucket,
                                              "--key", f"kind/e2e/{name}/terraform.tfstate"))
        require(obj.get("ServerSideEncryption") == "AES256", f"unencrypted state for {name}")
        require(obj.get("VersionId"), f"state version missing for {name}")
        return obj["VersionId"]

    versions = {name: state_version(name) for name in names}
    target = names[0]
    previous = lab.execution(target)["sequence"]
    message = "updated-s3-state"
    lab.patch(target, inputs={"message": message})
    await_apply(target, previous)
    require(lab.get("iacstack-quickstart", "cm", target)["data"]["message"] == message,
            "second apply did not update the resource managed by the saved state")
    require(state_version(target) != versions[target], "second apply did not update its S3 state")
    require(state_version(names[1]) == versions[names[1]], "one stack overwrote another stack's S3 state")
    objects = json.loads(lab.artifact_command("list-objects-v2", "--bucket", bucket, "--prefix", "kind/e2e/"))
    require({e["Key"] for e in objects.get("Contents", [])} ==
            {f"kind/e2e/{name}/terraform.tfstate" for name in names},
            "unexpected state key or leftover lock")


def stack_status_cli(lab, name):
    output = lab.cli("status", name, "-n", STACKS, "-o", "json")
    require("private-fleet-fixture-not-for-display" not in output, "Status leaked a private annotation.")
    view = json.loads(output)
    require(view["requestReadStatus"] == "Found" and view["observedAt"].endswith("Z"),
            "Status must identify the request read and UTC observation time.")
    return view


def check_request_cli(lab, name, state):
    view = stack_status_cli(lab, name)
    slot = lab.get(STACKS, "iacstackreconcilerequests.iacstack.io", name)
    status = lab.stack(name)["status"]
    attempt = status["execution"]
    request = view["request"]
    require(request["state"] == state and request["uid"] == slot["metadata"]["uid"] and
            request["sequence"] == 2 and view["lastReconcileRequest"] == status["lastReconcileRequest"],
            "CLI disagrees with the request slot or receipt.")
    if state == "WaitingForExecution":
        workflow = lab.get(WORKFLOWS, "workflow", attempt["workflow"])
        require(view["state"] == "waiting" and view["execution"]["phase"] == "Waiting" and
                request["waitingFor"] == {"sequence": attempt["sequence"], "namespace": WORKFLOWS,
                                          "name": attempt["workflow"], "uid": workflow["metadata"]["uid"]},
                "CLI did not identify the exact active Workflow or confused waiting with approval.")
    else:
        require("waitingFor" not in request and view["workflow"]["name"] == attempt["workflow"],
                "Accepted request still points to the previous attempt.")


def check_fleet_cli(lab, waiting, suspended, workflow):
    # Reuse stacks that already exist in this scenario and the host's kubectl
    # pointing at this disposable cluster. The native Argo gate is not a
    # controller-managed approval, even though it is visibly Waiting.
    selector = "e2e.iacstack.io/fleet=triggers"
    private = "private-fleet-fixture-not-for-display"
    lab.kubectl("-n", STACKS, "label", "iacstack", waiting, suspended, selector)
    lab.kubectl("-n", STACKS, "annotate", "iacstack", waiting, f"e2e.iacstack.io/private={private}")

    def fleet(*args):
        output = lab.cli("list", "-n", STACKS, "-l", selector, "-o", "json", *args)
        require(private not in output, "Fleet CLI exposes a private stack annotation.")
        return json.loads(output)

    rows = fleet()
    require({(row["namespace"], row["name"], row["state"]) for row in rows} ==
            {(STACKS, waiting, "waiting"), (STACKS, suspended, "suspended")},
            "Fleet CLI did not limit its results to the namespaced label selection.")
    rows = fleet("--state", "waiting")
    require(len(rows) == 1 and rows[0]["name"] == waiting and rows[0]["conditionCurrent"] is True
            and rows[0]["workflow"] == {"namespace": WORKFLOWS, "name": workflow},
            "The waiting row did not identify the current stack and its exact Workflow.")
    require(fleet("--state", "approval") == [],
            "Fleet CLI incorrectly classified a native workflow wait as managed approval.")


def reconciliation_triggers(lab):
    name = "on-demand-check"
    resource = "iacstackreconcilerequests.iacstack.io"
    actor = "trigger-requester"
    other = "unauthorized-check"
    lab.new(name, cidr=CHANGE)
    initial_gate = lab.wait("gate inicial", lambda: lab.gate(name))
    lab.approval(initial_gate, "Approve")
    first = lab.terminal(name, "Ready", reason="Verified")
    # Verify the permissions of the actual chart-installed controller, not
    # only the separately managed, opt-in requester grant below.
    deployment = lab.get(STACKS, "deployment", "iacstack-controller")
    require(deployment["metadata"].get("annotations", {}).get("meta.helm.sh/release-name") ==
            "iacstack-controller", "The controller was not installed by the chart.")
    service_account = deployment["spec"]["template"]["spec"]["serviceAccountName"]
    controller = f"--as=system:serviceaccount:{STACKS}:{service_account}"
    for verb, resource_name, expected in (
        ("get", resource, "yes"), ("list", resource, "yes"), ("watch", resource, "yes"),
        ("create", resource, "no"), ("patch", resource, "no"), ("update", resource, "no"),
        ("delete", resource, "no"), ("create", "iacstackapprovals.iacstack.io", "no"),
    ):
        access = lab.kubectl(controller, "-n", STACKS, "auth", "can-i", verb, resource_name, check=False)
        require(access.stdout.strip() == expected, f"Chart RBAC for {verb} {resource_name}: {access.stdout}")
    stack_uid = lab.stack(name)["metadata"]["uid"]
    lab.new(other, suspend=True)
    other_uid = lab.wait("UID do outro IaCStack", lambda: (lab.stack(other) or {}).get("metadata", {}).get("uid"))
    for slot, uid in ((name, stack_uid), (other, other_uid)):
        lab.apply({
            "apiVersion": "iacstack.io/v1beta1", "kind": "IaCStackReconcileRequest",
            "metadata": {"name": slot, "namespace": STACKS},
            "spec": {"stackUID": uid, "sequence": 0},
        })
    lab.apply(
        {"apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": actor, "namespace": STACKS}},
        {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
         "metadata": {"name": actor, "namespace": STACKS},
         "rules": [{"apiGroups": ["iacstack.io"], "resources": ["iacstackreconcilerequests"],
                    "resourceNames": [name], "verbs": ["get", "patch"]}]},
        {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
         "metadata": {"name": actor, "namespace": STACKS},
         "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": actor},
         "subjects": [{"kind": "ServiceAccount", "name": actor, "namespace": STACKS}]},
    )
    identity = f"--as=system:serviceaccount:{STACKS}:{actor}"

    def request(sequence, target=name, *, check=True):
        return lab.kubectl(identity, "-n", STACKS, "patch", resource, target, "--type=merge",
                           "-p", json.dumps({"spec": {"sequence": sequence}}), check=check)

    require(request(1, other, check=False).returncode != 0, "Actor triggered an unauthorized stack.")
    require(lab.kubectl(identity, "-n", STACKS, "patch", "iacstack", name, "--type=merge",
                        "-p", '{"spec":{"suspend":true}}', check=False).returncode != 0,
            "Actor can edit the IaCStack.")
    require(lab.kubectl(identity, "-n", STACKS, "auth", "can-i", "create",
                        "iacstackapprovals.iacstack.io", check=False).stdout.strip() == "no",
            "Actor can approve.")
    require(lab.kubectl(identity, "-n", STACKS, "patch", resource, name, "--type=merge",
                        "-p", '{"spec":{"stackUID":"another"}}', check=False).returncode != 0,
            "Actor can retarget the request.")

    # These slots are seeded and triggered by the administrator. The API
    # request stays visible in the slot without being acknowledged as a run.
    blocked = "dependency-blocked-check"
    lab.new(blocked, dependsOn=[{"name": other}])
    lab.wait("dependência não pronta", lambda: lab.reason(blocked) == "DependencyBlocked")
    lab.apply({
        "apiVersion": "iacstack.io/v1beta1", "kind": "IaCStackReconcileRequest",
        "metadata": {"name": blocked, "namespace": STACKS},
        "spec": {"stackUID": lab.stack(blocked)["metadata"]["uid"], "sequence": 0},
    })
    for deferred, reason in ((other, "Suspended"), (blocked, "DependencyBlocked")):
        stack = lab.stack(deferred)
        result = lab.kubectl("-n", STACKS, "patch", resource, deferred, "--type=merge",
                             "-p", '{"spec":{"sequence":1}}')
        require(result.returncode == 0, f"Admin could not request {deferred}.")
        lab.wait(f"motivo público {reason}", lambda: lab.reason(deferred) == reason)
        slot = lab.get(STACKS, resource, deferred)
        current = lab.stack(deferred)
        require(slot["spec"]["sequence"] == 1 and
                current["metadata"]["generation"] == stack["metadata"]["generation"] and
                not current.get("status", {}).get("lastReconcileRequest") and not lab.workflows(deferred),
                f"Deferred request was launched or acknowledged: {deferred}.")
        expected = "Suspended" if deferred == other else "WaitingForDependencies"
        require(stack_status_cli(lab, deferred)["request"]["state"] == expected,
                f"CLI did not report {reason} for {deferred}.")

    lab.external_change(name)
    request(1)
    gate = lab.wait("gate após pedido sob demanda", lambda: lab.gate(name))
    require(lab.execution(name)["trigger"] == "OnDemand", "Unexpected request trigger.")
    require(lab.stack(name)["status"]["lastReconcileRequest"]["workflow"] == gate[0], "Request not linked to attempt.")
    require_cidr(lab, name, EXTERNAL)
    request(1)
    request(2)
    lab.wait("espera antes do reinício", lambda: lab.reason(name) == "Waiting")
    check_request_cli(lab, name, "WaitingForExecution")
    lab.rollout_controller()
    lab.wait("mesma aprovação após reinício", lambda: lab.gate(name) == gate)
    require(len(lab.workflows(name)) == 2, "Another execution overlapped a pending approval.")
    lab.wait("estado de espera visível no IaCStack", lambda: lab.reason(name) == "Waiting")
    check_fleet_cli(lab, name, other, gate[0])
    check_request_cli(lab, name, "WaitingForExecution")
    require(lab.get(STACKS, resource, name)["spec"]["sequence"] == 2 and
            lab.stack(name)["status"]["lastReconcileRequest"]["sequence"] == 1,
            "The operator cannot distinguish newer input from the in-flight acknowledgement.")
    require_cidr(lab, name, EXTERNAL)
    lab.approval(gate, "Approve")
    followup = lab.terminal(name, "Ready", after=first["sequence"] + 1, reason="NoChanges")
    require(followup["trigger"] == "OnDemand" and followup["sequence"] == first["sequence"] + 2,
            "Pending request was not processed exactly once.")
    ack = lab.stack(name)["status"]["lastReconcileRequest"]
    slot = lab.get(STACKS, resource, name)
    require(ack["uid"] == slot["metadata"]["uid"] and ack["sequence"] == 2 and
            ack["workflow"] == followup["workflow"] and followup["workflowUID"],
            "The request acknowledgement did not match its final Workflow identity.")
    check_request_cli(lab, name, "Accepted")
    require("scheduledFor" not in followup and "triggerSchedule" not in followup,
            "An API request must not masquerade as a periodic slot.")
    require(lab.reason(name) == "NoChanges", "No-op was not distinguishable on the stack.")
    require_cidr(lab, name, CHANGE)
    request(2)
    require(request(1, check=False).returncode != 0, "A previous request sequence was accepted.")
    lab.rollout_controller()
    require(len(lab.workflows(name)) == 3, "Request replayed after restart.")

    scheduled = "calendar-check"
    lab.new(scheduled, reconciliation={"driftCheckSchedule": {"cron": "* * * * *", "timeZone": "UTC"}})
    baseline = lab.terminal(scheduled, "Ready")
    rejected = lab.kubectl("-n", STACKS, "patch", "iacstack", scheduled, "--type=merge",
                           "-p", '{"spec":{"reconciliation":{"driftCheckInterval":"10m"}}}', check=False)
    require(rejected.returncode != 0, "The API accepted interval and calendar together.")
    run = lab.terminal(scheduled, "Ready", after=baseline["sequence"], reason="NoChanges")
    require(run["trigger"] == "DriftCheck", "Cron did not run the normal drift path.")
    require(run["triggerSchedule"] == "Cron", "The CRD did not preserve the cron trigger diagnostic.")
    require(run["scheduledFor"].endswith("Z") and run["scheduledAt"].endswith("Z"),
            "Periodic timestamps must use UTC.")
    due = datetime.fromisoformat(run["scheduledFor"])
    reserved = datetime.fromisoformat(run["scheduledAt"])
    require(due.second == 0 and due.microsecond == 0 and due <= reserved,
            "Cron status must distinguish the exact due minute from reservation.")


def multinamespace(lab):
    """Exercise actual Argo and separate backend states with an identical CR name."""
    require(lab.install_via_helm, "Multinamespace requires Helm-managed controller permissions.")
    domain_a, domain_b = "e2e-faturas", "e2e-cartoes"
    name, alias, executor = "same-domain-stack", "e2e-domain", "domain-executor"
    approver = "domain-approver"
    for namespace in (domain_a, domain_b):
        lab.kubectl("create", "namespace", namespace)
        lab.kubectl("-n", namespace, "create", "serviceaccount", executor)
        role = {
            "apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
            "metadata": {"name": executor, "namespace": namespace},
            "rules": [
                {"apiGroups": [""], "resources": ["configmaps", "secrets"],
                 "verbs": ["get", "list", "create", "update", "patch", "delete"]},
                {"apiGroups": ["coordination.k8s.io"], "resources": ["leases"],
                 "verbs": ["get", "list", "create", "update", "patch", "delete"]},
                {"apiGroups": ["argoproj.io"], "resources": ["workflowtaskresults"],
                 "verbs": ["create", "patch"]},
            ],
        }
        template = independent_template(alias, False, lab.runner_image, lab.args.engine)
        template["metadata"]["namespace"] = namespace
        template["spec"]["templates"][0]["steps"].insert(1, [{"name": "approval", "template": "approval"}])
        template["spec"]["templates"].append({"name": "approval", "suspend": {}})
        script = (HERE / "independent.sh").read_text()
        script = script.replace('mode="$(jq -er .intent.operation <<<"$intent")"',
                                'mode="$(jq -er .intent.operation <<<"$intent")"\ndomain="$(jq -er .intent.namespace <<<"$intent")"')
        script = script.replace("binding=\"kind:e2e-target/$slot\"", "binding=\"kind:$domain/$slot\"")
        script = script.replace("-n e2e-target", '-n "$domain"').replace(
            "namespace=e2e-state", 'namespace="$domain"').replace("TF_VAR_namespace=e2e-target", 'TF_VAR_namespace="$domain"')
        lab.apply(role, template, configmap("e2e-fixture", namespace, {"main.tf": (HERE / "main.tf").read_text(),
                                                                      "independent.sh": script}),
                  configmap(f"control-{name}", namespace, {"mode": "run"}))
        lab.kubectl("-n", namespace, "create", "rolebinding", executor, f"--role={executor}",
                    f"--serviceaccount={namespace}:{executor}")
        lab.kubectl("-n", namespace, "create", "serviceaccount", approver)
        lab.kubectl("-n", namespace, "create", "role", approver, "--verb=get,update",
                    "--resource=workflows.argoproj.io")
        lab.kubectl("-n", namespace, "create", "rolebinding", approver, f"--role={approver}",
                    f"--serviceaccount={namespace}:{approver}")

    values_path = lab.diagnostics / "controller-values.yaml"
    values = yaml.safe_load(values_path.read_text())
    local = copy.deepcopy(next(item for item in values["workflows"] if item["name"] == "iacstack-independent"))
    local.pop("namespace")
    local.update(name=alias, namespaceMode="stack", templateRef={"name": alias}, serviceAccountName=executor)
    # Keep the original aliases untouched; this local alias exercises the new mapping keys.
    output_names = local["parameters"]["output"]
    for legacy, modern in (("state", "executionProgress"), ("authorization", "authorizationRequest"),
                           ("result", "executionResult"), ("resolvedSource", "executionBinding")):
        if legacy in output_names:
            output_names[modern] = output_names.pop(legacy)
    values["workflows"].append(local)
    values["controller"]["watchAllNamespaces"] = True
    values_path.write_text(yaml.safe_dump(values))
    lab.install_chart()

    def stack(namespace, stack_name, cidr):
        return {
            "apiVersion": "iacstack.io/v1beta1", "kind": "IaCStack",
            "metadata": {"name": stack_name, "namespace": namespace},
            "spec": {"sourceRef": {"repository": SOURCE, "path": "simulator"},
                     "workflowRef": {"name": alias}, "inputs": {"cidr": cidr},
                     "lifecycle": {"deletionPolicy": "Retain"}},
        }

    lab.apply(stack(domain_a, name, BASELINE), stack(domain_b, name, CHANGE))

    def suspended_workflow(namespace):
        current = lab.get(namespace, "iacstack", name).get("status", {}).get("execution", {})
        workflow_name = current.get("workflow")
        if not workflow_name:
            return None
        wf = lab.get(namespace, "workflow", workflow_name, missing=True)
        if not wf:
            return None
        for node_id, node in wf.get("status", {}).get("nodes", {}).items():
            if node.get("type") == "Suspend" and node.get("phase") == "Running":
                return workflow_name, node_id
        return None

    pending = {ns: lab.wait(f"native suspend {ns}/{name}", lambda ns=ns: suspended_workflow(ns))
               for ns in (domain_a, domain_b)}
    for ns in pending:
        require(lab.get(ns, "configmap", name, missing=True) is None, "Apply ran before resume.")

    def resume(actor_namespace, target_namespace, *, check=True):
        identity = f"system:serviceaccount:{actor_namespace}:{approver}"
        workflow_name, node_id = pending[target_namespace]
        workflow = lab.get(target_namespace, "workflow", workflow_name)
        node = workflow["status"]["nodes"][node_id]
        require(node["phase"] == "Running" and node["type"] == "Suspend", "Approval node was not suspended.")
        # Argo's native resume updates the suspended node and writes the Workflow back.
        # Use the same Kubernetes update permission, not the test administrator identity.
        node.update(phase="Succeeded", finishedAt=datetime.now().astimezone().isoformat())
        return lab.kubectl("-n", target_namespace, "replace", "-f", "-",
                           "--as", identity, data=json.dumps(workflow), check=check)

    foreign = resume(domain_a, domain_b, check=False)
    require(foreign.returncode != 0 and "forbidden" in foreign.stderr.lower(),
            "The Faturas approver was not denied when attempting to resume the Cartoes workflow.")
    resume(domain_a, domain_a)
    state_uids = []
    for namespace, other, cidr in ((domain_a, domain_b, BASELINE), (domain_b, domain_a, CHANGE)):
        def finished():
            current = lab.get(namespace, "iacstack", name).get("status", {}).get("execution", {})
            return current if (current.get("result") == "Ready" and current.get("reason") == "Verified"
                               and current.get("finishedAt")) else None

        attempt = lab.wait(f"terminal {namespace}/{name}", finished)
        workflow = lab.get(namespace, "workflow", attempt["workflow"])
        require(workflow["spec"]["serviceAccountName"] == executor, "Workflow used wrong executor.")
        pods = lab.get(namespace, "pods", selector=f"workflows.argoproj.io/workflow={attempt['workflow']}")["items"]
        require(pods and all(p["spec"]["serviceAccountName"] == executor for p in pods),
                "Workflow pods did not use the namespace-local identity.")
        target = lab.get(namespace, "configmap", name)
        require(json.loads(target["data"]["network.json"])["vpc"]["cidr"] == cidr, "Wrong target value.")
        states = {s["metadata"]["uid"] for s in lab.get(namespace, "secrets")["items"]
                  if s["metadata"]["name"].startswith("tfstate-")}
        require(states, "No namespace-local backend state.")
        state_uids.append(states)
        if namespace == domain_a:
            require(suspended_workflow(domain_b) == pending[domain_b]
                    and lab.get(domain_b, "configmap", name, missing=True) is None,
                    "Resuming Faturas changed the Cartoes gate or target.")
            resume(domain_b, domain_b)
        identity = f"system:serviceaccount:{namespace}:{executor}"
        for verb, resource in (("get", "secrets"), ("create", "iacstackapprovals"),
                               ("patch", "iacstackreconcilerequests")):
            require(lab.kubectl("auth", "can-i", verb, resource, "-n", other, "--as", identity,
                                check=False).returncode != 0, f"{identity} unexpectedly can {verb} {resource} in {other}.")
    require(not state_uids[0] & state_uids[1], "Stacks did not use distinct backend states.")

    values["controller"]["watchAllNamespaces"] = False
    values_path.write_text(yaml.safe_dump(values))
    lab.install_chart()
    outside = "outside-scope"
    lab.apply(stack(domain_b, outside, CHANGE))
    # Successful legacy operation after the new controller rolls out gives the
    # unwatched fixture time to surface any accidental reconciliation.
    inside = "inside-scope"
    lab.new(inside, workflow="iacstack-independent")
    lab.terminal(inside, "Ready")
    require(not lab.get(domain_b, "iacstack", outside).get("status"),
            "Restricted controller touched a stack outside its namespace.")
    require(not lab.get(domain_b, "workflows", selector=f"iacstack.io/stack-name={outside}")["items"],
            "Restricted controller launched a Workflow outside its namespace.")


def ondemand_governance(lab):
    from ondemand_governance import run
    run(lab)


SCENARIOS = {
    "ondemand-governance": ondemand_governance,
    "s3-state": s3_state,
    "html-report": html_report,
    "managed-approval": managed_approval,
    "quickstart": quickstart,
    "reconciliation-triggers": reconciliation_triggers,
    "governed": governed,
    "independent": independent,
    "approvals": approvals,
    "dependencies": dependencies,
    "retries": retries,
    "disappearance": disappearance,
    "deletion": deletion,
    "suspended-deletion": suspended_deletion,
    "concurrency": concurrency,
    "approved-stale": approved_stale,
    "restart-active": restart_active,
    "changed-target": changed_target,
    "partial-apply": partial_apply,
    "brownfield": brownfield,
    "multinamespace": multinamespace,
}


def cluster_prefix(value):
    if not re.fullmatch(r"iacstack-[a-z0-9][a-z0-9-]{0,22}", value):
        raise argparse.ArgumentTypeError("Expected a short iacstack- cluster prefix")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster-prefix", default="iacstack-e2e", type=cluster_prefix)
    parser.add_argument("--engine", choices=("tofu", "terraform"), default="tofu",
                        help="Binário usado em todos os cenários. Padrão: tofu.")
    parser.add_argument("--scenario", action="append", choices=SCENARIOS, help="Executa apenas os cenários escolhidos.")
    parser.add_argument("--keep-cluster", action="store_true", help="Preserva o cluster e seu kubeconfig para inspeção.")
    parser.add_argument("--timeout", type=int, default=240, help="Tempo limite em segundos por espera.")
    parser.add_argument("--diagnostics", default=Path(tempfile.gettempdir()) / "iacstack-e2e",
                        help="Diretório pai para diagnósticos.")
    args = parser.parse_args()
    lab = Lab(args)
    failed = []
    try:
        lab.setup()
        for name in args.scenario or SCENARIOS:
            print(f"\n=== {name} ===", flush=True)
            try:
                SCENARIOS[name](lab)
                print(f"PASS {name}", flush=True)
            except (AssertionError, RuntimeError, KeyError, StopIteration, subprocess.TimeoutExpired) as error:
                # Emit the last scenario call site before a shared wait/command helper.
                frame = error.__traceback__
                site = frame.tb_lineno
                while frame:
                    if frame.tb_frame.f_code.co_filename == __file__ and frame.tb_frame.f_code.co_name not in {
                        "main", "wait", "command", "require", "kubectl", "cli", "helm"
                    }:
                        site = frame.tb_lineno
                    frame = frame.tb_next
                print(f"SCENARIO run_{site}", file=sys.stderr, flush=True)
                print(f"FAIL {name}: {error}", file=sys.stderr, flush=True)
                failed.append(name)
        if lab.quickstart_image and (not args.scenario or "quickstart" in args.scenario) and not failed and not args.keep_cluster:
            print("\n=== helm-uninstall ===", flush=True)
            stack = yaml.safe_load((QUICKSTART / "stack.yaml").read_text())
            stack["apiVersion"] = "iacstack.io/v1beta1"
            name = stack["metadata"]["name"]
            namespace = "iacstack-quickstart"
            states = {item["metadata"]["uid"] for item in lab.get(namespace, "secrets")["items"]}
            require(states, "O quickstart não criou o state no Kubernetes.")
            lab.helm("uninstall", "iacstack-controller", "--wait", "--timeout", "4m")
            require(lab.stack(name), "A desinstalação removeu o CRD ou a IaCStack.")
            require(lab.get(namespace, "cm", name), "A desinstalação removeu o recurso gerenciado.")
            remaining = {item["metadata"]["uid"] for item in lab.get(namespace, "secrets")["items"]}
            require(states <= remaining, "A desinstalação removeu o state.")
            lab.kubectl("get", "crd", "workflows.argoproj.io")
            print("PASS helm-uninstall", flush=True)
    finally:
        lab.cli_dir.cleanup()
        if lab.created:
            try:
                lab.collect()
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                print(f"Coleta parcial de diagnóstico: {error}", file=sys.stderr)
            finally:
                lab.close()
        elif lab.images_built:
            lab.close()
        if lab.diagnostics.exists():
            print(f"Diagnóstico: {lab.diagnostics}")
        if args.keep_cluster and lab.kubeconfig.exists():
            print(f"Cluster: {lab.cluster} · Kubeconfig: {lab.kubeconfig}")
    if failed:
        print("Cenários com falha: " + ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())

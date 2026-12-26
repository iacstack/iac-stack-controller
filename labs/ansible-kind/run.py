#!/usr/bin/env python3
"""Run the isolated Ansible integration against a published IaC Stack release."""
from argparse import ArgumentParser, Namespace
from pathlib import Path
from shutil import which
from tempfile import gettempdir
import json
import re
import sys

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tests/e2e"))
from run import ARGO_CHART, FIXTURES, Lab, STACKS, WORKFLOWS, command, download_argo_chart, parameter, require

NAME = "ansible-nginx"
PAGE = "ansible-nginx-page"
SA = "iacstack-ansible-lab"
DESIRED = "managed-by-ansible"
DRIFT = "manually-drifted"
REPO = "https://github.com/iacstack/iac-stack-controller.git"
BASELINE = "v0.3.0"
V020_CHART_DIGEST = "sha256:795201abfcf2637b66896128a141caa5c9afc1746c8c40be150bc7c2591f29bc"
NGINX = "docker.io/library/nginx:1.28.0-alpine"


def manifest(kind, name, namespace=WORKFLOWS, *, api="v1", **fields):
    return {"apiVersion": api, "kind": kind, "metadata": {"name": name, "namespace": namespace}, **fields}


class AnsibleLab(Lab):
    def setup(self):
        missing = [name for name in ("docker", "git", "helm", "kind", "kubectl") if not which(name)]
        require(not missing, f"Missing prerequisites on PATH: {', '.join(missing)}")
        print(f"Starting disposable Kind cluster {self.cluster} (IaC Stack {self.args.release})", flush=True)
        self.diagnostics.mkdir(parents=True, mode=0o700)
        self.revision = command("git", "rev-parse", "HEAD").stdout.strip()
        require(re.fullmatch(r"[0-9a-f]{40}", self.revision), "Expected a checked-out commit")
        self.image = f"iacstack-ansible:{self.cluster}"
        self.images = [self.image]
        command("docker", "build", "--build-arg", f"RELEASE={self.args.release}", "-t", self.image, HERE, capture=False)
        self.images_built = True
        self.created = True
        command("kind", "create", "cluster", "--name", self.cluster, "--kubeconfig", self.kubeconfig,
                "--wait", "180s", capture=False)
        command("kind", "load", "docker-image", self.image, "--name", self.cluster, capture=False)
        for ns in (WORKFLOWS, STACKS):
            self.kubectl("create", "namespace", ns)

        argo_chart = self.diagnostics / f"{ARGO_CHART}.tgz"
        download_argo_chart(argo_chart)
        command("helm", "upgrade", "--install", "argo-workflows", argo_chart,
                "--kubeconfig", self.kubeconfig, "--namespace", WORKFLOWS,
                "-f", FIXTURES / "argo-values.yaml", "--wait", "--timeout", "5m", capture=False)
        self.kubectl("wait", "--for=condition=Established", "crd/workflows.argoproj.io",
                     "crd/workflowtemplates.argoproj.io", "--timeout=120s")

        rbac = "rbac.authorization.k8s.io"
        rule = [
            {"apiGroups": [""], "resources": ["configmaps"], "resourceNames": [PAGE], "verbs": ["get", "patch"]},
            {"apiGroups": [""], "resources": ["configmaps"], "verbs": ["create"]},
            {"apiGroups": ["argoproj.io"], "resources": ["workflowtaskresults"], "verbs": ["create", "patch"]},
        ]
        self.apply(
            manifest("ServiceAccount", SA),
            manifest("Role", SA, api=f"{rbac}/v1", rules=rule),
            manifest("RoleBinding", SA, api=f"{rbac}/v1",
                     subjects=[{"kind": "ServiceAccount", "name": SA, "namespace": WORKFLOWS}],
                     roleRef={"apiGroup": rbac, "kind": "Role", "name": SA}),
            manifest("WorkflowTemplate", NAME, api="argoproj.io/v1alpha1", spec={
                "entrypoint": "ansible",
                "arguments": {"parameters": [{"name": "intent"}]},
                "templates": [{"name": "ansible", "activeDeadlineSeconds": 120,
                               "container": {"image": self.image, "imagePullPolicy": "Never",
                                             "command": ["/bin/bash", "/lab/run-workflow.sh"],
                                             "env": [{"name": "INTENT", "value": "{{workflow.parameters.intent}}"},
                                                     {"name": "WORKFLOW", "value": "{{workflow.name}}"},
                                                     {"name": "LAB_REVISION", "value": self.revision}]},
                               "outputs": {"parameters": [parameter("resolved-source"),
                                                          parameter("execution-result")]}}],
            }),
        )
        for ns, resource in ((STACKS, "configmaps"), (WORKFLOWS, "secrets")):
            result = self.kubectl(f"--as=system:serviceaccount:{WORKFLOWS}:{SA}", "-n", ns,
                                  "auth", "can-i", "create", resource, check=False)
            require(result.stdout.strip() == "no", f"Runner can create {resource} in {ns}")

        # Pull only the immutable, published chart revision and check Helm's
        # resolved OCI digest; the lab branch itself is not the controller.
        chart_uri = "oci://ghcr.io/iacstack/charts/iacstack-controller"
        version = self.args.release.removeprefix("v")
        chart = self.diagnostics / f"iacstack-controller-{version}.tgz"
        pulled = command("helm", "pull", chart_uri, "--version", version, "--destination", self.diagnostics)
        digest = re.search(r"(?m)^Digest: (sha256:[a-f0-9]{64})$", pulled.stderr + pulled.stdout)
        require(digest and chart.is_file(), "Published chart download or digest missing")
        if self.args.release == "v0.2.0":
            require(digest[1] == V020_CHART_DIGEST, "Published v0.2.0 chart digest differs from the expected release")
        metadata = yaml.safe_load(command("helm", "show", "chart", chart).stdout)
        require(str(metadata["version"]) == version and
                str(metadata["appVersion"]).removeprefix("v") == version,
                "Chart and app version must match the requested release")
        print(f"Published release {self.args.release}; Helm digest {digest[1]}", flush=True)
        config = {
            "controller": {"stackNamespace": STACKS},
            "image": {"tag": self.args.release},
            "defaultWorkflow": NAME,
            "workflows": [{"name": NAME, "namespace": WORKFLOWS,
                           "templateRef": {"name": NAME}, "serviceAccountName": SA,
                           "contract": {"authorization": False},
                           "parameters": {"input": {"intent": "intent"},
                                          "output": {"resolvedSource": "resolved-source",
                                                     "result": "execution-result"}}}],
        }
        if tuple(map(int, version.split("."))) >= (0, 3, 0):
            config["controller"]["watchAllNamespaces"] = False
        values = self.diagnostics / "values.yaml"
        values.write_text(yaml.safe_dump(config))
        self.helm("upgrade", "--install", "iacstack-controller", chart, "--values", values,
                  "--wait", "--timeout", "5m")
        self.kubectl("wait", "--for=condition=Established", "crd/iacstacks.iacstack.io",
                     "crd/iacstackreconcilerequests.iacstack.io", "--timeout=120s")

    def page(self, missing=False):
        return self.get(WORKFLOWS, "configmap", PAGE, missing=missing)

    def assert_execution(self, run, outcome):
        workflow = run["workflow"]
        live = self.get(WORKFLOWS, "workflow", workflow)
        require(live["spec"]["serviceAccountName"] == SA, "Unexpected workflow ServiceAccount")
        pod = self.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={workflow}")["items"]
        require(len(pod) == 1 and pod[0]["spec"]["serviceAccountName"] == SA,
                "Ansible did not run in exactly one pod with the expected ServiceAccount")
        logs = self.kubectl("-n", WORKFLOWS, "logs", pod[0]["metadata"]["name"], "-c", "main").stdout
        require(f"ANSIBLE_LAB_OUTCOME={outcome}" in logs and "PLAY RECAP" in logs,
                "No Ansible evidence for expected outcome")
        if outcome == "noop":
            require(re.search(r"changed=0\b", logs), "Ansible reported changes on the idempotent run")
        print(f"PASS {outcome} Argo workflow={workflow} sequence={run['sequence']}", flush=True)

    def nginx(self):
        self.apply(manifest("Deployment", NAME, api="apps/v1", spec={
            "replicas": 1,
            "selector": {"matchLabels": {"app": NAME}},
            "template": {"metadata": {"labels": {"app": NAME}}, "spec": {
                "automountServiceAccountToken": False,
                "containers": [{"name": "nginx", "image": NGINX,
                                "volumeMounts": [{"name": "page", "mountPath": "/usr/share/nginx/html",
                                                  "readOnly": True}],
                                "ports": [{"containerPort": 80}],
                                "readinessProbe": {"httpGet": {"path": "/", "port": 80}}}],
                "volumes": [{"name": "page", "configMap": {"name": PAGE}}],
            }},
        }))
        self.kubectl("-n", WORKFLOWS, "rollout", "status", f"deployment/{NAME}", "--timeout=180s")

    def http(self, expected):
        def fetch():
            result = self.kubectl("--request-timeout=8s", "-n", WORKFLOWS, "exec", f"deployment/{NAME}",
                                  "--", "wget", "-qO-", "http://127.0.0.1/", check=False)
            return result.returncode == 0 and expected in result.stdout

        self.wait(f"Nginx serves {expected!r}", fetch, timeout=180)
        print(f"PASS HTTP contains {expected}", flush=True)

    def nginx_identity(self):
        deploy = self.get(WORKFLOWS, "deployment", NAME)
        pods = self.get(WORKFLOWS, "pod", selector=f"app={NAME}")["items"]
        require(len(pods) == 1, "Expected one Nginx pod")
        return (deploy["metadata"]["generation"], pods[0]["metadata"]["uid"],
                [c["restartCount"] for c in pods[0]["status"]["containerStatuses"]])

    def wait_execution(self, outcome, after=0):
        def probe():
            run = self.execution(NAME)
            if run.get("sequence", 0) <= after or not run.get("finishedAt"):
                return None
            if run.get("result") == "Ready" and run.get("reason") == outcome:
                return run
            raise AssertionError(f"Execution completed with {run.get('result')} / {run.get('reason')}; expected {outcome}")

        return self.wait(f"{NAME} -> {outcome} after {after}", probe)

    def emit_failure(self):
        stack = self.stack(NAME) or {}
        status = stack.get("status", {})
        print("Lab stack conditions:",
              [(c.get("type"), c.get("reason")) for c in status.get("conditions", [])], flush=True)
        for workflow in self.workflows(NAME)[-3:]:
            name = workflow["metadata"]["name"]
            print(f"Workflow {name}: {workflow.get('status', {}).get('phase')}", flush=True)
            pods = self.get(WORKFLOWS, "pods", selector=f"workflows.argoproj.io/workflow={name}")["items"]
            for pod in pods:
                print("Pod containers:",
                      [(c.get("name"), c.get("state")) for c in pod.get("status", {}).get("containerStatuses", [])],
                      flush=True)
                logs = self.kubectl("--request-timeout=10s", "-n", WORKFLOWS, "logs",
                                    pod["metadata"]["name"], "-c", "main", "--tail=35", check=False)
                print(logs.stdout, flush=True)

    def scenario(self):
        require(self.page(missing=True) is None, "The ConfigMap must be absent before Ansible runs")
        # Older published releases support text only. Never stringify a boolean.
        inputs = {"lab_heading": DESIRED}
        if tuple(map(int, self.args.release[1:].split("."))) >= (0, 7, 0):
            inputs["lab_show_title"] = False
        self.apply(manifest("IaCStack", NAME, STACKS, api="iacstack.io/v1alpha1", spec={
            "inputs": inputs,
            "sourceRef": {"repository": REPO, "path": "labs/ansible-kind", "version": self.revision},
            "workflowRef": {"name": NAME},
            "lifecycle": {"deletionPolicy": "Retain"},
        }))
        first = self.wait_execution("Verified")
        self.assert_execution(first, "create")
        created = self.page()
        title = "<title>IaC Stack Ansible</title>" if inputs.get("lab_show_title", True) else ""
        require(created["data"]["index.html"] == f"<!doctype html>{title}<h1>{DESIRED}</h1>",
                "Ansible did not create the expected page")
        self.nginx()
        self.http(DESIRED)
        if self.args.profile == "first":
            require(len(self.workflows(NAME)) == 1, "Expected exactly one workflow for the first visit")
            print(f"PASS First Nginx with Ansible on {self.args.release}", flush=True)
            return
        original = self.nginx_identity()

        self.apply(manifest("IaCStackReconcileRequest", NAME, STACKS, api="iacstack.io/v1alpha1",
                            spec={"stackUID": self.stack(NAME)["metadata"]["uid"], "sequence": 0}))

        def request(sequence):
            self.kubectl("-n", STACKS, "patch", "iacstackreconcilerequest", NAME, "--type=merge",
                         "-p", json.dumps({"spec": {"sequence": sequence}}))

        self.kubectl("-n", WORKFLOWS, "patch", "configmap", PAGE, "--type=merge",
                     "-p", json.dumps({"data": {"index.html": DRIFT}}))
        self.http(DRIFT)
        request(1)
        repaired = self.wait_execution("Verified", after=first["sequence"])
        self.assert_execution(repaired, "repair")
        self.http(DESIRED)
        updated = self.page()
        require(updated["metadata"]["uid"] == created["metadata"]["uid"], "Drift repair recreated the ConfigMap")
        require(self.nginx_identity() == original, "Drift repair restarted or replaced Nginx")

        request(2)
        noop = self.wait_execution("NoChanges", after=repaired["sequence"])
        self.assert_execution(noop, "noop")
        require(self.page()["metadata"]["resourceVersion"] == updated["metadata"]["resourceVersion"],
                "No-op wrote to the ConfigMap")
        require(self.nginx_identity() == original, "No-op restarted or replaced Nginx")
        self.http(DESIRED)
        require(len(self.workflows(NAME)) == 3, "Expected exactly one workflow per intent")
        print(f"PASS Ansible on {self.args.release}: ConfigMap creation, observed HTTP drift, repair and idempotency", flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostics", default=str(Path(gettempdir()) / "iacstack-ansible"),
                        help="Directory for lab logs and the isolated kubeconfig")
    parser.add_argument("--release", default=BASELINE, help=f"Exact published stable tag (default: {BASELINE})")
    parser.add_argument("--profile", choices=("first", "full"), default="first",
                        help="First HTTP page only, or also run drift repair and idempotence")
    parser.add_argument("--keep-cluster", action="store_true",
                        help="Leave the throwaway cluster for local inspection; delete it manually afterwards")
    args = parser.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.release):
        parser.error("--release must be an exact stable version, e.g. v0.2.0")
    lab = AnsibleLab(Namespace(engine="tofu", scenario=["ansible"], timeout=300,
                               diagnostics=args.diagnostics, keep_cluster=args.keep_cluster,
                               release=args.release, profile=args.profile))
    try:
        lab.setup()
        lab.scenario()
        if args.keep_cluster:
            print("Local preview (open http://127.0.0.1:8080 in your browser):", flush=True)
            print(f'  kubectl --kubeconfig "{lab.kubeconfig}" -n {WORKFLOWS} '
                  f'port-forward deployment/{NAME} 8080:80 --address 127.0.0.1', flush=True)
    except Exception:
        try:
            lab.collect()
            lab.emit_failure()
        except Exception as error:
            print(f"Diagnostic collection unavailable: {error}", file=sys.stderr)
        raise
    finally:
        lab.close()
        if args.keep_cluster and lab.kubeconfig.exists():
            print(f'Remove the retained cluster: kind delete cluster --name "{lab.cluster}" '
                  f'--kubeconfig "{lab.kubeconfig}"', flush=True)


if __name__ == "__main__":
    main()

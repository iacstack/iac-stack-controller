"""Public example wiring. Real approval and cloud IAM require a fresh cluster."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import unittest
from unittest.mock import patch

import yaml

if __package__:
    from .profile_sources import PUBLISHED, profile_script, profile_sources
else:
    from profile_sources import PUBLISHED, profile_script, profile_sources


ROOT = Path(__file__).resolve().parents[2] / "website/static/examples"
CURRENT = "v0.9.2"
EXAMPLES_REF = "be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c"
SCRIPTS = ROOT.parents[2] / "scripts/terraform"
DOCS = ROOT.parents[1] / "content/docs"
KIND_GUIDE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "acceptance/manual_kind.py"))


class ManualGuides(unittest.TestCase):
    @staticmethod
    def page(name, lang=""):
        return (DOCS / (name + lang + ".md")).read_text(encoding="utf-8")

    @classmethod
    def kind_pages(cls):
        return {name: KIND_GUIDE["blocks"](cls.page("getting-started/" + name)) for name in KIND_GUIDE["PAGES"]}

    @staticmethod
    def historical_blocks():
        # Only for regression of the v0.8.5 hosted replay parser. Never feed
        # this fixture to run() or use it as evidence for the current guide.
        return json.loads(Path(__file__).with_name("kind-v0.8.5-blocks.json").read_text())

    def test_no_replay_from_pr_or_incomplete_guide(self):
        with patch.dict("os.environ", {"GITHUB_EVENT_NAME": "pull_request"}), \
                patch("subprocess.check_output") as fetch, patch("subprocess.run") as execute:
            with self.assertRaisesRegex(SystemExit, "official hosted documentation dispatch"):
                KIND_GUIDE["run"]("v9.9.9")
            fetch.assert_not_called()
            execute.assert_not_called()
        # The published replay must fail closed on unsigned preview commands.
        with self.assertRaises(ValueError):
            KIND_GUIDE["session"](self.kind_pages(), "approve")
        pages = self.historical_blocks()
        for index, invalid in ((9, ""), (10, ""), (12, ""), (8, "aws sts get-caller-identity\n")):
            damaged = pages["quickstart"].copy()
            damaged[index] = invalid + (damaged[index] if invalid else "")
            with self.subTest(index=index), self.assertRaises(ValueError):
                KIND_GUIDE["session"]({**pages, "quickstart": damaged}, "approve")
        for name in ("install-cli", "quickstart-review"):
            pages[name].append("do-not-replay-this-block\n")
        for decision in ("approve", "reject"):
            self.assertNotIn("do-not-replay", KIND_GUIDE["session"](pages, decision))

    def test_stale_guide_and_missing_plugin_cannot_skip_acceptance(self):
        repo = KIND_GUIDE["REPO"]
        env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": repo, "RUNNER_OS": "Linux",
               "GITHUB_WORKFLOW_REF": f"{repo}/.github/workflows/documentation-acceptance.yml@refs/heads/main"}
        with patch.dict("os.environ", env), \
                patch("subprocess.check_output", return_value=b'{"assets":[]}') as fetch, \
                patch("subprocess.run") as execute:
            with self.assertRaisesRegex(SystemExit, "published plugin"):
                KIND_GUIDE["run"]("v9.9.9")
            fetch.assert_called_once()
            execute.assert_not_called()

    def test_commands_match_in_both_languages(self):
        paths = ["getting-started/" + name for name in KIND_GUIDE["PAGES"]]
        paths += ["eks-labs/_index", "eks-labs/s3"]
        paths += [f"eks-labs/{prefix}-{name}" for prefix in ("s3", "manual")
                  for name in ("setup", "reject", "cleanup", "troubleshooting")]
        for guide in paths:
            with self.subTest(guide=guide):
                commands = KIND_GUIDE["blocks"](self.page(guide))
                self.assertEqual(commands, KIND_GUIDE["blocks"](self.page(guide, ".pt-br")))
                script = "".join(commands)
                if sys.platform != "win32":
                    subprocess.run(["bash", "-n"], input=script, text=True, check=True)
                self.assertNotRegex(script, r"(?i)kustomize|configmap|\.html?\b|\.sh\b|git clone|go (build|install)|argo node|curl .*?\|\s*(ba)?sh\b")
                self.assertNotRegex(script, r"(?m)/main/|:latest\b|:v0\.4\.|/sg-root")

    @staticmethod
    def engine_page(source, engine="argo"):
        sections = r'\{\{< engine-part "(argo|tekton)" >\}\}(.*?)\{\{< engine-part "end" >\}\}'
        return re.sub(sections, lambda m: m[2] if m[1] == engine else "", source, flags=re.S)

    def test_kind_engine_switch(self):
        for lang in ("", ".pt-br"):
            page = self.page("getting-started/quickstart", lang)
            self.assertEqual(page.count("{{< engine-tabs >}}"), 1)
            self.assertLess(page.index("{#step-2}"), page.index("{{< engine-tabs >}}"))
            for engine in ("argo", "tekton"):
                selected = self.engine_page(page, engine)
                self.assertNotIn("engine-part", selected)
                commands = "".join(KIND_GUIDE["blocks"](selected))
                self.assertNotRegex(selected, "hello-stack|KIT_COMMIT|MODULE_COMMIT|RUNNER_IMAGE_DIGEST|platform-system")
                self.assertEqual(commands.count("helm install argo-workflows"), int(engine == "argo"))
                self.assertEqual(commands.count("tektoncd/pipeline/"), int(engine == "tekton"))
                directory = "terraform-nginx/" + ("tekton/" if engine == "tekton" else "")
                for file in ("values.yaml", "resources.yaml", "workflow.yaml"):
                    asset = ("" if file == "resources.yaml" else CURRENT + "/") + directory + file
                    self.assertIn("/examples/" + asset, commands)
                    self.assertIn(f'lab-file "{asset}"', selected)
                self.assertEqual(commands.count("kubectl iacstack approve "), 2)
                for stack in ("web-stack", "echo-stack"):
                    self.assertIn(f"kubectl iacstack approve {stack} -n iacstack-quickstart --plan-id PLAN_ID", commands)
                self.assertLess(commands.index(".approval.planID"), commands.index("kubectl iacstack plan "))
                self.assertLess(commands.index("--plan-id PLAN_ID"), commands.index("execution.closure}"))
                if sys.platform != "win32":
                    subprocess.run(["bash", "-n"], input=commands, text=True, check=True)
            self.assertNotIn("engine-part", page.split("{#step-5}")[1])

    def test_kind_tekton_terraform(self):
        base = ROOT / "terraform-nginx"
        folder = base / "tekton"
        values = yaml.safe_load((folder / "values.yaml").read_text())
        self.assertIs(values["controller"]["watchAllNamespaces"], True)
        alias, = values["workflows"]
        self.assertEqual(alias["engine"], "tekton")
        self.assertEqual(alias["name"], yaml.safe_load((base / "stack.yaml").read_text())["spec"]["workflowRef"]["name"])
        pipeline = yaml.safe_load((folder / "workflow.yaml").read_text())
        self.assertEqual(pipeline["metadata"], {"name": alias["pipelineRef"]["name"], "namespace": alias["namespace"]})
        self.assertEqual(self.pipeline_digest(pipeline), alias["pipelineRef"]["sha256"])
        plan, approval, apply = pipeline["spec"]["tasks"]
        self.assertEqual(approval["taskRef"]["kind"], "IaCStackApprovalGate")
        for task in (plan, apply):
            for step in task["taskSpec"]["steps"]:
                if step["command"] != ["git"] and sys.platform != "win32":
                    script = SCRIPTS.parent / step["args"][0].split("/scripts/")[1]
                    subprocess.run([step["command"][0], "-n", str(script)], check=True)
        script = (SCRIPTS / "apply.sh").read_text()
        self.assertLess(script.index("iacstack authorization claim"), script.index("terraform apply"))
        def resources(path):
            return {(obj["kind"], obj["metadata"]["name"]): obj
                    for obj in yaml.safe_load_all((path / "resources.yaml").read_text())}
        argo, tekton = resources(base), resources(folder)
        for key in (("Role", "iacstack-quickstart"), ("ClusterRole", "iacstack-quickstart-claim")):
            self.assertEqual(argo[key], tekton[key])
        self.assertIn(("ServiceAccount", alias["serviceAccountName"]), tekton)
        self.assertEqual(tekton["Role", "iacstack-quickstart-review"]["rules"],
                         [{"apiGroups": [""], "resources": ["secrets"], "verbs": ["create"]}])

    def test_kind_echo_stack(self):
        base = ROOT / "terraform-http-echo"
        stack = yaml.safe_load((base / "stack.yaml").read_text())
        preview = yaml.safe_load((base / "stack-preview.yaml").read_text())
        self.assertRegex(preview["spec"]["sourceRef"].pop("version"), r"^[0-9a-f]{40}$")
        self.assertEqual(stack, preview)
        self.assertEqual(stack["metadata"], {"name": "echo-stack"})
        self.assertEqual(stack["spec"]["sourceRef"]["path"], "examples/terraform-http-echo")
        self.assertEqual(stack["spec"]["workflowRef"]["name"], "terraform-manual")
        guide = self.engine_page(self.page("getting-started/quickstart"))
        self.assertIn('beta/terraform-http-echo/stack.yaml', guide)
        self.assertIn("kubectl iacstack approve echo-stack -n iacstack-quickstart --plan-id PLAN_ID", guide)
        self.assertIn("2 to add, 0 to change, 0 to destroy", guide)
        self.assertIn("services/iacstack-echo:80/proxy/", guide)

    def test_kind_shared_terraform_workflow(self):
        base = ROOT / "terraform-nginx"
        guide = self.engine_page(self.page("getting-started/quickstart"))
        commands = "".join(KIND_GUIDE["blocks"](guide))
        url = ("https://raw.githubusercontent.com/iacstack/iac-stack-controller/"
               "{{% quickstart-ref %}}/website/static/examples/")
        self.assertNotIn("$LAB", commands)
        self.assertNotIn("hello-stack", guide)
        self.assertIn("kubectl scale deployment iacstack-demo --replicas=5", commands)
        self.assertIn("0 to add, 1 to change, 0 to destroy", guide)
        for name in ("values", "resources", "workflow", "stack"):
            prefix = {"resources": "", "stack": "beta/"}.get(name, CURRENT + "/")
            filename = f"{prefix}terraform-nginx/{name}.yaml"
            self.assertIn(f'-f {url}{filename}', commands)
            self.assertIn(f'lab-file "{filename}"', guide)
        current = ROOT / CURRENT / base.name
        values = yaml.safe_load((current / "values.yaml").read_text())
        self.assertIs(values["controller"]["watchAllNamespaces"], True)
        alias, = values["workflows"]
        manifest = yaml.safe_load((ROOT / "beta" / base.name / "stack.yaml").read_text())
        self.assertNotIn("namespace", manifest["metadata"])
        self.assertNotIn("stackNamespace", values["controller"])
        self.assertEqual(alias["serviceAccountName"], "iacstack-runner")
        self.assertEqual(alias["namespace"], "argo")
        self.assertIn("-n argo --create-namespace --wait", commands)
        self.assertEqual((current / "workflow.yaml").read_text().count("value: argo/iacstack-kind-state"), 2)
        for lang in ("", ".pt-br"):
            for page in ("quickstart", "quickstart-review"):
                self.assertNotIn("STACK_NS", self.page("getting-started/" + page, lang))
        self.assertIn("kubectl get iacstack web-stack -n iacstack-quickstart", commands)
        for action in ("plan", "approve"):
            self.assertIn(f'kubectl iacstack {action} web-stack -n iacstack-quickstart', commands)
        stack = manifest["spec"]
        self.assertEqual(stack["workflowRef"]["name"], alias["name"])
        self.assertEqual(stack["reconciliation"]["driftCheckInterval"], "2m")
        source = stack["sourceRef"]
        self.assertEqual(source["repository"], "https://github.com/iacstack/iac-stack-controller.git")
        self.assertEqual(manifest["apiVersion"], "iacstack.io/v1beta1")
        self.assertRegex(source["version"], r"^[0-9a-f]{40}$")
        preview = yaml.safe_load((base / "stack-preview.yaml").read_text())
        self.assertEqual(manifest["spec"], preview["spec"])
        self.assertIn('/tree/{{% quickstart-ref %}}/' + source["path"], guide)
        for name in ("main.tf", "index.html"):
            self.assertTrue((ROOT.parents[2] / source["path"] / name).is_file())
        self.assertNotIn("module.yaml", guide)
        raw = (current / "workflow.yaml").read_text()
        self.assertNotRegex(raw, r"web-stack|nginx|platform-system|configmap://|mountPath: /module")
        self.assertEqual((SCRIPTS.parent / "runner/checkout.sh").read_text().count('fetch -q --depth 1 "$repo" "$ref"'), 1)
        self.assertIn("check_revision", (SCRIPTS / "apply.sh").read_text())
        flow = yaml.safe_load(raw)
        self.assertEqual(alias["templateRef"]["name"], flow["metadata"]["name"])
        self.assertEqual(alias["namespace"], flow["metadata"]["namespace"])
        self.assertEqual(alias["serviceAccountName"], flow["spec"]["serviceAccountName"])
        for step in flow["spec"]["templates"]:
            if "container" in step and sys.platform != "win32":
                subprocess.run(["bash", "-n"], input=step["container"]["args"][0], text=True, check=True)
        resources = list(yaml.safe_load_all((base / "resources.yaml").read_text()))
        role, = [obj for obj in resources if obj["kind"] == "ClusterRole"]
        binding, = [obj for obj in resources if obj["kind"] == "ClusterRoleBinding"]
        self.assertEqual(binding["roleRef"]["name"], role["metadata"]["name"])
        account, = [obj["metadata"] for obj in resources if obj["kind"] == "ServiceAccount"]
        self.assertEqual(account, {"name": alias["serviceAccountName"], "namespace": alias["namespace"]})
        for obj in resources:
            if obj["kind"].endswith("Binding"):
                self.assertEqual(obj["subjects"], [{"kind": "ServiceAccount", **account}])
        self.assertEqual(role["rules"], [
            {"apiGroups": ["iacstack.io"], "resources": ["iacstacks"], "verbs": ["get"]},
            {"apiGroups": ["iacstack.io"], "resources": ["iacstackclaims"], "verbs": ["create"]},
        ])

    def pipeline_digest(self, pipeline):
        # Tekton v1.20.0 admission normalizes the gate timeout and adds empty defaults.
        plan, approval, apply = pipeline["spec"]["tasks"]
        self.assertEqual(approval["timeout"], "2h")
        approval["timeout"] = "2h0m0s"
        for task in (plan, apply):
            inline = task["taskSpec"]
            inline.setdefault("metadata", {})
            inline.setdefault("spec", None)
            for step in inline["steps"]:
                step.setdefault("computeResources", {})
        # Match Go encoding/json for the admitted Pipeline, including HTML escapes.
        spec = json.dumps(pipeline["spec"], sort_keys=True, separators=(",", ":"))
        for character in "<>&":
            spec = spec.replace(character, f"\\u{ord(character):04x}")
        return hashlib.sha256(spec.encode()).hexdigest()

    def test_eks_quickstart_engine_choices(self):
        path = "eks-labs/s3"
        for lang in ("", ".pt-br"):
            source = self.page(path, lang)
            legacy = self.page("getting-started/tekton-drift", lang)
            self.assertIn('engine-legacy "/docs/eks-labs/s3" "tekton" "s3-state"', legacy)
            self.assertIn('list: never', legacy)
            self.assertNotIn('aws s3api', legacy)
            self.assertEqual(source.count("{{< engine-tabs >}}"), 1)
            self.assertLess(source.index("{#step-2}"), source.index("{{< engine-tabs >}}"))
            self.assertNotRegex(source, r"(?m)^(?:title|linkTitle):.*(?:PVC|S3)")
            for engine in ("argo", "tekton"):
                with self.subTest(path=path, lang=lang, engine=engine):
                    page = self.engine_page(source, engine)
                    script = "".join(KIND_GUIDE["blocks"](page))
                    self.assertNotIn("engine-part", page)
                    self.assertNotRegex(script, r"\$(?:REF|LAB|PLAN_ID|WORKFLOW_UID|STACK_UID)\b|\bjq\b")
                    self.assertEqual(script.count("helm upgrade --install iacstack-controller"), 1)
                    self.assertEqual(script.count("helm install argo-workflows"), int(engine == "argo"))
                    self.assertEqual(script.count("tektoncd/pipeline/"), int(engine == "tekton"))
                    self.assertNotIn("workflow.serviceAccount.create", script)
                    self.assertNotIn("--version 2.0.20", script)
                    self.assertIn(" --plan-id PLAN_ID", script)
                    prefix = "/{{% quickstart-ref %}}/website/static/examples/"
                    files = re.findall(r'lab-file "([^"]+)"', page)
                    expected = {f"{CURRENT}/terraform-eks/{engine}/{f}.yaml" for f in ("values", "workflow")}
                    expected.update({f"terraform-eks/{engine}/resources.yaml", "terraform-eks/trust.json"})
                    expected.update("beta/terraform-eks/" + f for f in ("stack.yaml", "queue-stack.yaml"))
                    self.assertEqual(set(files), expected)
                    for filename in files:
                        self.assertTrue((ROOT / filename).is_file())
                        self.assertIn(prefix + filename, script)
                    self.assertIn("ENGINE_NS=" + engine, script)
                    self.assertNotRegex(page, "KIT_COMMIT|RUNNER_IMAGE_DIGEST|IACSTACK_ARGO_|cloudformation")
                    optional = re.findall(r'{{< lab-example "(?!end).*? >}}(.*?){{< lab-example "end" >}}', page, re.S)
                    markers = ["aws iam create-role", "aws s3 mb", "aws s3api head-object", "queue-stack.yaml"]
                    self.assertEqual(len(optional), len(markers))
                    for part, marker in zip(optional, markers):
                        self.assertIn(marker, part)
                        self.assertNotIn(marker, page.replace(part, ""))
                    self.assertIn("aws:policy/PowerUserAccess", optional[0])
                    self.assertIn("Status=Enabled", optional[1])
                    self.assertIn("put-bucket-encryption", optional[1])
                    self.assertIn("BlockPublicPolicy=true", optional[1])
                    state = optional[2]
                    self.assertIn(state, page.split("{#verified}")[1].split("{#cleanup}")[0])
                    self.assertIn('kubectl get -f stack.yaml', state)
                    self.assertIn('{"states/"}{.metadata.namespace}{"/"}{.metadata.name}{"/"}{.metadata.uid}{"/terraform.tfstate"}', state)
                    self.assertIn('head-object --bucket "$STATE_BUCKET" --key "$STATE_KEY"', state)
                    self.assertIn('--expected-bucket-owner "$ACCOUNT_ID"', state)
                    self.assertNotIn('$EXAMPLE_BUCKET', state)
                    steps = ["aws eks describe-cluster",
                             "helm upgrade --install", "aws sts get-caller-identity", "aws s3api head-bucket", "/resources.yaml",
                             "aws eks create-pod-identity-association", "kubectl create -f stack.yaml",
                             "kubectl iacstack approve bucket-stack", "aws s3api put-bucket-tagging", '"destroy":true', "=Destroyed"]
                    indices = [script.index(step) for step in steps]
                    self.assertEqual(indices, sorted(indices))
                    if sys.platform != "win32":
                        subprocess.run(["bash", "-n"], input=script.replace("{{% quickstart-ref %}}", "main"),
                                       text=True, check=True)

    def test_linux_install_and_review_order(self):
        install = (DOCS.parents[1] / "layouts/_shortcodes/plugin-install.html").read_text()
        self.assertIn("releases/download/" + PUBLISHED + "/", install)
        self.assertIn("kubectl-iacstack-" + PUBLISHED + "-%s.zip", install)
        self.assertIn('{{< install-091 >}}', self.page("getting-started/install-cli"))
        active = (DOCS.parents[1] / "layouts/_shortcodes/install-091.html").read_text()
        self.assertIn('T "iac_version"', active)
        self.assertIn('kubectl-iacstack-${VERSION}-%s.zip', active)
        order = ["-fsSL", "<details>", "Get-FileHash", "shasum -a 256", "sha256sum",
                 "</details>", "Expand-Archive", "unzip -q", "chmod +x", "export PATH", "kubectl iacstack version"]
        self.assertEqual([active.index(x) for x in order], sorted(active.index(x) for x in order))
        self.assertNotIn("<details", install)
        markers = ["-fsSLO %s%s", "kubectl-iacstack-SHA256SUMS", "sha256sum", "grep -F '  %s' | %s -c -",
                   "unzip %s", "install -m 0755", "kubectl iacstack version"]
        positions = [install.index(marker) if marker != "kubectl iacstack version"
                     else install.rindex(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Get-FileHash",install)
        self.assertIn("shasum -a 256",install)
        self.assertIn("Expand-Archive",install)
        self.assertIn("Copy-Item",install)
        for index, reject, setup_page in (
            ("getting-started/quickstart", "getting-started/quickstart-review", None),
            ("eks-labs/_index", "eks-labs/manual-reject", "eks-labs/manual-setup"),
            ("eks-labs/s3", "eks-labs/s3-reject", "eks-labs/s3-setup"),
        ):
            with self.subTest(index=index):
                commands = KIND_GUIDE["blocks"](self.engine_page(self.page(index)))
                script = "".join(commands)
                setup = "".join(KIND_GUIDE["blocks"](self.page(setup_page))) if setup_page else ""
                if index == "eks-labs/_index":
                    self.assertIn("VERSION=v0.9.1", setup + script)
                    self.assertIn('--version "${VERSION#v}"', script)
                else:
                    namespace = "iacstack-system"
                    self.assertIn("VERSION=" + CURRENT, script)
                    self.assertIn('--version "${VERSION#v}" -n ' + namespace, script)
                    self.assertIn("/docs/getting-started/install-cli", self.page(index))
                    self.assertIn("Verified", self.page(index))
                    self.assertIn("execution.closure}'=Confirmed", script)
                self.assertNotIn("kubectl iacstack reject ", script)
                if index == "eks-labs/_index":
                    self.assertIn("--step plan", script)
                    review = ["approvalState"]
                    completion = "--for=condition=Ready"
                else:
                    create = 'kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/' if index == "getting-started/quickstart" else "kubectl create -f stack.yaml"
                    review = [create, ".approval.pending}'=true",
                              ".approval.workflowUID", ".approval.planID"]
                    completion = "execution.closure}"
                install_cmd = "helm install" if index == "eks-labs/_index" else "helm upgrade --install"
                ordered = [install_cmd + " iacstack-controller", *review, "kubectl iacstack plan ",
                           "kubectl iacstack approve ", completion]
                positions = [script.index(step) for step in ordered]
                self.assertEqual(positions, sorted(positions))
                self.assertGreater(script.rindex("kubectl get iacstack "), positions[-1])
                for cmd, page in (("approve", index), ("reject", reject)):
                    decisions = [b for b in KIND_GUIDE["blocks"](self.engine_page(self.page(page))) if f"kubectl iacstack {cmd} " in b]
                    self.assertEqual(len(decisions), 2 if cmd == "approve" else 1)
                    for decision in decisions:
                        if index == "eks-labs/_index":
                            self.assertIn('--plan-id "$PLAN_ID"', decision)
                            for field in ("workflowUID", "planID"):
                                self.assertIn(".approval." + field, decision)
                        else:
                            # The reviewer supplies the exact ID read before viewing the plan.
                            # Never silently fetch the latest plan when submitting a decision.
                            self.assertTrue(decision.strip().endswith("--plan-id PLAN_ID"))
                            self.assertNotIn("kubectl get", decision)

    def test_kind_pins_and_exclusive_decisions(self):
        commands = "".join(KIND_GUIDE["blocks"](self.engine_page(self.page("getting-started/quickstart"))))
        self.assertNotRegex(commands, r"\baws |IACSTACK_ARGO_|sed ")
        version = PUBLISHED
        pages = self.historical_blocks()
        KIND_GUIDE["require_release_guide"](pages, "v0.8.5")
        for other in ("dev/adoption-dx", "main", "v0.6.0"):
            wrong = [block.replace("REF=v0.8.5", "REF=" + other) for block in pages["quickstart"]]
            with self.subTest(ref=other), self.assertRaises(SystemExit):
                KIND_GUIDE["require_release_guide"]({**pages, "quickstart": wrong}, "v0.8.5")
        for lang in ("", ".pt-br"):
            page = self.page("getting-started/quickstart", lang)
            self.assertIn("  - /docs/getting-started/quickstart-kubernetes/", page)
            self.assertEqual(page.count("{#cleanup}"), 1)
            blocks = KIND_GUIDE["blocks"](page)
            self.assertEqual(blocks[0].strip(), "kind create cluster --name iacstack-quickstart --wait 2m")
            self.assertEqual(blocks[1].strip(), "kubectl config current-context\nkubectl get storageclass")
            self.assertIn('test "$(kubectl config current-context)" = kind-iacstack-quickstart &&', blocks[-1])
            self.assertIn("kind delete cluster --name iacstack-quickstart", blocks[-1])
            self.assertNotIn("quickstart-kubernetes", self.page("getting-started/_index", lang))
        for name in KIND_GUIDE["MANIFESTS"]:
            self.assertTrue((ROOT / "kind-lab" / name).is_file())
        self.assertEqual(commands.count("kubectl iacstack approve "), 2)
        self.assertNotIn("kubectl iacstack reject ", commands)
        self.assertIn(".approval.pending}'=true", commands)
        self.assertLess(commands.index(".approval.planID"), commands.index("kubectl iacstack plan "))
        self.assertLess(commands.index(" --plan-id PLAN_ID"), commands.index("execution.closure}'=Confirmed"))
        stack = yaml.safe_load((ROOT / "kind-lab/quickstart-stack.yaml").read_text())
        source = stack["spec"]["sourceRef"]
        flow = profile_sources(ROOT / "kind-lab/quickstart-manual.yaml")
        self.assertEqual(stack["spec"]["workflowRef"]["name"], "iacstack-kind-review")
        self.assertRegex(source["version"], r"^[a-f0-9]{40}$")
        self.assertIn("revision=" + source["version"], flow)
        self.assertIn("module=" + source["path"], flow)
        self.assertTrue((ROOT.parents[2] / source["path"] / "main.tf").is_file())
        self.assertIn("iacstack-runner-opentofu:" + version, flow)
        for chosen, other in (("approve", "reject"), ("reject", "approve")):
            session = KIND_GUIDE["session"](pages, chosen)
            self.assertEqual(session.count("kubectl iacstack " + chosen + " "), 1)
            self.assertNotIn("kubectl iacstack " + other + " ", session)
            if sys.platform != "win32":
                subprocess.run(["bash", "-n"], input=session, text=True, check=True)

    def check_volume_cleanup(self, commands, claim):
        # Completed Argo pods can keep pvc-protection active after destroy.
        release = 'delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground'
        verified = (commands.rindex("Destroyed:Verified") if "Destroyed:Verified" in commands
                    else commands.index("Verified:Confirmed",commands.index("=Destroyed")))
        protected = commands[verified:commands.index(release)]
        self.assertIn('test -n "$STACK_UID"', protected)
        self.assertIn("{.metadata.uid}", protected)
        if commands.index("STACK_UID=") < verified:
            self.assertIn('= "$STACK_UID"', protected)
        self.assertLess(commands.index(release), commands.index("delete pvc " + claim))
        self.assertNotIn("finalizers", commands)

    def test_checkout_and_shared_steps(self):
        refs = set()
        for file in (p for d in ("terraform", "runner", "ansible") for p in (SCRIPTS.parent / d).rglob("*.sh")):
            if sys.platform != "win32":
                shell = "sh" if file.name in ("opa.sh", "publish.sh") else "bash"
                subprocess.run([shell, "-n", str(file)], check=True)
            self.assertNotRegex(file.read_text(), "web-stack|bucket-stack|queue-stack|iacstack-quickstart|terraform-manual")
        for folder, backend in (("terraform-nginx", "pvc"), ("terraform-eks", "s3")):
            for engine in ("argo", "tekton"):
                path = ROOT / folder
                if backend == "s3" or engine == "tekton":
                    path /= engine
                raw = (path / "workflow.yaml").read_text()
                spec = yaml.safe_load(raw)["spec"]
                if engine == "argo":
                    templates = {t["name"]: t for t in spec["templates"]}
                    init, fetch, checkout = templates["plan"]["initContainers"]
                    steps = [t["container"] for t in templates.values() if "container" in t]
                else:
                    plan, _, apply = spec["tasks"]
                    init, fetch, checkout, *steps = plan["taskSpec"]["steps"]
                    steps.extend(apply["taskSpec"]["steps"])
                self.assertEqual(checkout["name"], "checkout")
                for step in (init, fetch, checkout):
                    self.assertEqual(step["command"], ["git"])
                self.assertEqual(init["args"][0], "init")
                self.assertEqual(fetch["args"][2], "fetch")
                ref = fetch["args"][-1]
                self.assertRegex(ref, "^[a-f0-9]{40}$")
                refs.add(ref)
                self.assertEqual(checkout["args"][2:], ["checkout", ref, "--", "scripts/runner", "scripts/terraform"])
                self.assertEqual(raw.count("value: " + backend + "\n"), 2)
                for step in steps:
                    arg, = step["args"]
                    self.assertRegex(arg, r"^/workspace/(work/)?tools/scripts/(runner|terraform)/[\w/-]+\.sh$")
                    self.assertTrue((SCRIPTS.parent / arg.split("/scripts/")[1]).is_file())
                self.assertIn(engine + "/plan.sh", raw)
                self.assertIn("/apply.sh", raw)
                self.assertNotRegex(raw, r"terraform (plan|apply|validate)|iacstack (intent|authorization)")
        self.assertEqual(len(refs), 1)

    def test_eks_s3_alias_and_identity(self):
        folder = ROOT / "terraform-eks"
        trust, = json.loads((folder / "trust.json").read_text())["Statement"]
        self.assertEqual(trust["Principal"], {"Service": "pods.eks.amazonaws.com"})
        self.assertEqual(set(trust["Action"]), {"sts:AssumeRole", "sts:TagSession"})
        self.assertEqual(trust["Condition"]["StringEquals"], {
            "aws:RequestTag/eks-cluster-arn": "CLUSTER_ARN",
            "aws:RequestTag/kubernetes-namespace": "ENGINE_NS",
            "aws:RequestTag/kubernetes-service-account": "iacstack-runner"})
        for name in ("stack", "queue-stack"):
            stack = yaml.safe_load((folder / (name + ".yaml")).read_text())
            self.assertEqual(stack["metadata"]["namespace"], "iacstack-quickstart")
            self.assertEqual(stack["spec"]["workflowRef"]["name"], "terraform-manual")
            src = stack["spec"]["sourceRef"]
            self.assertRegex(src["version"], "^[0-9a-f]{40}$")
            module = ROOT.parents[2] / src["path"]
            self.assertIn('backend "s3"', (module / "main.tf").read_text())
            self.assertTrue((module / ".terraform.lock.hcl").is_file())
        for engine in ("argo", "tekton"):
            path = folder / engine
            values = yaml.safe_load((path / "values.yaml").read_text())
            self.assertIs(values["controller"]["watchAllNamespaces"], True)
            alias, = values["workflows"]
            self.assertEqual((alias["name"], alias["namespace"], alias["serviceAccountName"]),
                             ("terraform-manual", engine, "iacstack-runner"))
            objects = list(yaml.safe_load_all((path / "resources.yaml").read_text()))
            role, = [r for r in objects if r["kind"] == "ClusterRole"]
            self.assertEqual(role["rules"], [
                {"apiGroups": ["iacstack.io"], "resources": ["iacstacks"], "verbs": ["get"]},
                {"apiGroups": ["iacstack.io"], "resources": ["iacstackclaims"], "verbs": ["create"]}])
            text = (path / "workflow.yaml").read_text()
            workflow = yaml.safe_load(text)
            if engine == "tekton":
                self.assertEqual(alias["pipelineRef"]["sha256"], self.pipeline_digest(workflow))
            text += (SCRIPTS / "backend/s3.sh").read_text() + (SCRIPTS / "validate.sh").read_text()
            text += (SCRIPTS / "apply.sh").read_text()
            for marker in ("AWS_CONTAINER_CREDENTIALS_FULL_URI", "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE",
                           "states/$namespace/$stack/$stack_uid/terraform.tfstate", "use_lockfile=true",
                           "encrypt=true", "allowed_account_ids", "del(.state_bucket)", "terraform validate"):
                self.assertIn(marker, text)
            self.assertLess(text.index("iacstack authorization claim"), text.index("terraform apply"))
            self.assertNotRegex(text, "sg-stack|bucket-stack|vpc_id|AWS_SECRET_ACCESS_KEY")
        cleanup = self.page("eks-labs/s3-cleanup")
        self.assertIn("aws eks delete-pod-identity-association", cleanup)
        self.assertNotIn("aws s3 rb", cleanup)

    def test_ansible_kind_engine_equivalence(self):
        folder = ROOT / "ansible-kind"
        stack = yaml.safe_load((folder / "stack.yaml").read_text())
        project = stack["spec"]["sourceRef"]
        self.assertRegex(project["version"], r"^[0-9a-f]{40}$")
        self.assertTrue((ROOT.parents[2] / project["path"] / "playbook.yml").is_file())
        for engine in ("argo", "tekton"):
            with self.subTest(engine=engine):
                path = ROOT / CURRENT / folder.name / engine
                guide = "getting-started/ansible-kind"
                commands = [KIND_GUIDE["blocks"](self.engine_page(self.page(guide, lang), engine))
                            for lang in ("", ".pt-br")]
                self.assertEqual(*commands)
                script = "\n".join(commands[0])
                if sys.platform != "win32":
                    subprocess.run(["bash", "-n"], input=script, text=True, check=True)
                for file in ("values.yaml", "resources.yaml", "workflow.yaml"):
                    self.assertIn(f"ansible-kind/{engine}/{file}", script)
                self.assertIn("kubectl iacstack plan " + stack["metadata"]["name"], script)
                self.assertIn("kubectl iacstack approve " + stack["metadata"]["name"], script)
                values = yaml.safe_load((path / "values.yaml").read_text())
                alias, = values["workflows"]
                self.assertEqual(alias["name"], stack["spec"]["workflowRef"]["name"])
                self.assertEqual(alias["namespace"], engine)
                self.assertTrue(alias["contract"]["controllerClaim"])
                self.assertTrue(alias["contract"]["reviewDigest"])
                resources = list(yaml.safe_load_all((folder / engine / "resources.yaml").read_text()))
                binding, = [o for o in resources if o["kind"] == "ClusterRoleBinding"]
                self.assertEqual(binding["metadata"]["name"], "iacstack-ansible-claim-" + engine)
                self.assertEqual(binding["subjects"], [{"kind": "ServiceAccount", "name": alias["serviceAccountName"],
                                                       "namespace": engine}])
                workflow = yaml.safe_load((path / "workflow.yaml").read_text())
                if engine == "tekton":
                    self.assertEqual(alias["pipelineRef"]["sha256"], self.pipeline_digest(workflow))
                    ref = alias["pipelineRef"]
                    plan, _, apply = workflow["spec"]["tasks"]
                    _, fetch, checkout, check, *_ = plan["taskSpec"]["steps"]
                    update, = apply["taskSpec"]["steps"]
                else:
                    ref = alias["templateRef"]
                    templates = {t["name"]: t for t in workflow["spec"]["templates"]}
                    _, fetch, checkout = templates["plan"]["initContainers"]
                    check, update = (templates[key]["container"] for key in ("plan", "apply"))
                self.assertEqual(ref["name"], workflow["metadata"]["name"])
                self.assertEqual(fetch["args"][-1], project["version"])
                self.assertEqual(checkout["args"][2:], ["checkout", project["version"], "--",
                                                       "scripts/runner", "scripts/ansible"])
                self.assertIn(EXAMPLES_REF + "/examples/ansible-nginx/Dockerfile.092", script)
                self.assertIn("VERSION=" + CURRENT, script)
                script = script.replace('"${VERSION#v}"', CURRENT[1:])
                self.assertEqual(check["image"], update["image"])
                self.assertIn("docker build -t " + check["image"] + " ", script)
                self.assertIn("kind load docker-image " + check["image"] + " ", script)
                for stage in ("plan", "apply"):
                    self.assertIn("kubectl iacstack logs page-stack -n iacstack-ansible --step "
                                  + stage + " --container main", script)
                for step, read_only in ((check, True), (update, False)):
                    target, = [m for m in step["volumeMounts"] if m["mountPath"] == "/site"]
                    self.assertEqual(target.get("readOnly", False), read_only)
                    self.assertTrue((SCRIPTS.parent / step["args"][0].split("/scripts/")[1]).is_file())

    def test_versioned_runner_files(self):
        repo = ROOT.parents[2]
        launcher = "examples/quickstart-runtime/run.sh"
        pin = "89e074cbd56dc54305954f6fcf54a60e645a43a9"
        paths = [repo / "examples/quickstart-composition/extra/workflow.yaml"]
        for version in ("v0.9.1", CURRENT):
            for example in ("terraform-nginx", "terraform-eks"):
                folder = ROOT / version / example
                paths.extend([folder / "tekton/workflow.yaml",
                              folder / ("argo/workflow.yaml" if example == "terraform-eks" else "workflow.yaml")])
                values = yaml.safe_load((folder / "tekton/values.yaml").read_text())
                pipeline = yaml.safe_load((folder / "tekton/workflow.yaml").read_text())
                digest = self.pipeline_digest(pipeline)
                self.assertEqual(values["workflows"][0]["pipelineRef"]["sha256"], digest)
            paths.extend([ROOT / version / "kind-lab/quickstart-manual.yaml",
                          ROOT / version / "eks-lab/quickstart-pvc.yaml"])
        for path in paths:
            raw = path.read_text()
            self.assertEqual(raw.count("/" + launcher), 2, path)
            if "/opt/kit/" in raw:
                self.assertEqual(re.findall(r"revision: ([a-f0-9]{40})", raw), [pin] * 4)
            else:
                self.assertIn("- examples/quickstart-runtime\n", raw)
                self.assertEqual(raw.count(pin), 2)
        if sys.platform != "win32":
            subprocess.run(["bash", "-n", str(repo / launcher)], check=True)

    def test_workflows_keep_shell_in_files(self):
        def mappings(node):
            if isinstance(node, dict):
                yield node
                for child in node.values():
                    yield from mappings(child)
            elif isinstance(node, list):
                for child in node:
                    yield from mappings(child)

        for guide in DOCS.rglob("*.md"):
            for block in re.findall(r"```ya?ml\n(.*?)\n```", guide.read_text(), re.S):
                self.assertNotRegex(block, r"command:\s*\[(?:/bin/)?(?:ba)?sh,\s*-[a-zA-Z]*c", str(guide))
                self.assertNotRegex(block, r"command:\s*\[(?:/bin/)?(?:ba)?sh\][\s\S]*?\n\s*source: \|", str(guide))

        repo = ROOT.parents[2]
        for root in (ROOT, repo / "examples", repo / "labs", repo / "references"):
            for path in root.rglob("*.y*ml"):
                for doc in yaml.safe_load_all(path.read_text()):
                    if not isinstance(doc, dict) or doc.get("kind") not in {
                            "Workflow", "WorkflowTemplate", "ClusterWorkflowTemplate",
                            "Pipeline", "Task", "PipelineRun", "TaskRun"}:
                        continue
                    for node in mappings(doc):
                        cmd = node.get("command")
                        if isinstance(cmd, list) and any(Path(part).name in ("bash", "sh") for part in cmd):
                            self.assertNotIn("source", node, str(path))
                            for arg in cmd + node.get("args", []):
                                self.assertNotRegex(arg, r"^-[a-zA-Z]*c", str(path))
                        if isinstance(node.get("script"), str):
                            self.assertRegex(node["script"], r"^#![^\n]*python", str(path))

    def test_legacy_eks_s3_assets(self):
        self.check_eks_flow("s3", "s3", "manual.yaml", "stack.yaml")

    def test_eks_pvc_alias_and_identity(self):
        self.check_eks_flow("manual", "_index", "pvc.yaml", "pvc-stack.yaml")

    def check_eks_flow(self, prefix, index, template, request):
        pages = [self.page("eks-labs/" + name) for name in (prefix + "-setup", index, prefix + "-cleanup")]
        commands = "".join(KIND_GUIDE["blocks"]("\n".join(pages)))
        folder = ROOT / "eks-lab"
        profile = "values.yaml" if prefix == "s3" else "native.yaml"
        values = yaml.safe_load((folder / ("quickstart-" + profile)).read_text())
        stack = yaml.safe_load((folder / ("quickstart-" + request)).read_text())
        role, binding = yaml.safe_load_all((folder / "quickstart-claim.yaml").read_text())
        sa, results, result_binding = yaml.safe_load_all((folder / "quickstart-runner.yaml").read_text())
        aliases = yaml.safe_load((folder / "controller-values.yaml").read_text())["workflows"]
        name = stack["spec"]["workflowRef"]["name"]
        if prefix == "s3":
            self.assertEqual(values["defaultWorkflow"], name)
            self.assertEqual(values["workflows"], [next(a for a in aliases if a["name"] == name)])
            execution_profile, = values["workflows"]
        else:
            self.assertEqual(name, "iacstack-manual-aws-sg")
            self.assertEqual(values["workflows"], [])
            execution_profile, = values["nativeWorkflows"]
            self.assertNotIn("templateRef", execution_profile)
        self.assertEqual(sa["metadata"]["name"], execution_profile["serviceAccountName"])
        for grant, r in ((binding, role), (result_binding, results)):
            self.assertEqual(grant["subjects"], [{"kind": "ServiceAccount", **sa["metadata"]}])
            self.assertEqual(grant["roleRef"]["name"], r["metadata"]["name"])
        self.assertEqual(role["rules"][0]["resourceNames"], [stack["metadata"]["name"]])
        self.assertEqual(role["rules"][1], {"apiGroups": ["iacstack.io"], "resources": ["iacstackclaims"], "verbs": ["create"]})
        self.assertEqual(results["rules"], [{"apiGroups": ["argoproj.io"], "resources": ["workflowtaskresults"], "verbs": ["create", "patch"]}])
        flow = profile_sources((folder if prefix == "s3" else ROOT / "v0.9.1" / folder.name) / ("quickstart-" + template))
        if prefix == "s3":
            grants = yaml.safe_load((folder / "quickstart-s3.json").read_text())["Statement"]
            rules = {grant["Sid"]: grant for grant in grants}
            bucket = "arn:aws:s3:::LAB_STATE_BUCKET"
            state = f'states/{stack["metadata"]["name"]}/terraform.tfstate'
            self.assertEqual(len(grants), 4)
            self.assertEqual(rules["ListStackAndArtifactPrefixes"], {
                "Sid": "ListStackAndArtifactPrefixes", "Effect": "Allow", "Action": "s3:ListBucket",
                "Resource": bucket, "Condition": {"StringLike": {"s3:prefix": [
                    state.rsplit("/", 1)[0] + "/", state, state + ".tflock", "artifacts/aws-sg/*"]}}})
            for sid, suffix in (("ReadWriteStackState", ""), ("ManageStackLock", ".tflock")):
                actions = ["s3:GetObject", "s3:PutObject"]
                if suffix:
                    actions.append("s3:DeleteObject")
                self.assertEqual(rules[sid], {"Sid": sid, "Effect": "Allow", "Action": actions,
                                              "Resource": f"{bucket}/{state}{suffix}"})
            keys = re.findall(r"^\s*key: (artifacts/aws-sg/\{\{workflow.uid\}\}/\S+)$", flow, re.M)
            self.assertEqual(len(keys), 4)
            artifacts = [bucket + "/" + k.replace("{{workflow.uid}}", "*") for k in keys]
            self.assertEqual(rules["ReadWriteWorkflowArtifacts"], {
                "Sid": "ReadWriteWorkflowArtifacts", "Effect": "Allow",
                "Action": ["s3:GetObject", "s3:PutObject"], "Resource": artifacts})
            self.assertIn('key=states/$stack/terraform.tfstate', flow)
            self.assertIn('-backend-config=use_lockfile=true', flow)
            self.assertNotIn("artifactGC:", flow)
            return
        ref, = re.findall(r"^REF=(.+)$", commands, re.M)
        self.assertEqual(ref, EXAMPLES_REF)
        self.assertIn("$REF/website/static/examples/eks-lab", commands)
        assets = [profile, "runner.yaml", "trust.json", "claim.yaml", request, template]
        assets.append("ec2.json")
        for suffix in assets:
            if suffix in (template, request):
                self.assertIn("$REF/website/static/examples/v0.9.1/eks-lab/quickstart-" + suffix, commands)
            else:
                self.assertIn("$LAB/quickstart-" + suffix, commands)
            self.assertTrue((folder / ("quickstart-" + suffix)).is_file())
        for linked in re.findall(r"/blob/([^ )]+?)/website/static/examples/eks-lab/quickstart-", "\n".join(pages)):
            self.assertEqual(linked, ref)
        version, = set(re.findall(r"^VERSION=(v\d+\.\d+\.\d+)$", commands, re.M))
        self.assertIn("iacstack-runner-terraform:" + version, flow)
        for val in stack["spec"]["sourceRef"].values():
            self.assertIn(val, flow)
        for marker in ("LAB_ACCOUNT_ID", "LAB_REGION", "LAB_VPC_ID"):
            self.assertIn("s/" + marker + "/", commands)
        self.assertIn('export AWS_PAGER=""', commands)
        first_mutation = "helm install argo-workflows"
        self.assertLess(commands.index("aws sts get-caller-identity"), commands.index(first_mutation))
        self.assertLess(commands.index("aws eks describe-cluster"), commands.index(first_mutation))
        self.assertLess(commands.index("aws eks describe-pod-identity-association"), commands.index("workflow.yaml"))
        self.assertIn("aws eks delete-pod-identity-association", commands)
        self.assertNotRegex(commands, r"aws s3|FullAccess|LAB_STATE_BUCKET|IACSTACK_ARGO_")
        self.assertIn("aws iam put-role-policy", commands)
        self.assertIn("aws iam delete-role-policy", commands)
        policy = yaml.safe_load((folder / "quickstart-ec2.json").read_text())
        statements = {st["Sid"]: st for st in policy["Statement"]}
        for st in policy["Statement"]:
            actions = st["Action"] if isinstance(st["Action"], list) else [st["Action"]]
            for action in actions:
                self.assertNotIn("*", action)
                if action == "sts:GetCallerIdentity" or action.startswith("ec2:Describe"):
                    continue
                self.assertTrue(action.startswith("ec2:"))
                self.assertTrue(st["Resource"].startswith("arn:aws:ec2:LAB_REGION:LAB_ACCOUNT_ID:"))
        self.assertTrue(statements["SelectLabVpc"]["Resource"].endswith("vpc/LAB_VPC_ID"))
        self.assertEqual(statements["TagOnlyAsPartOfCreation"]["Condition"]["StringEquals"]["ec2:CreateAction"], "CreateSecurityGroup")
        conditions = statements["ManageLabGroups"]["Condition"]
        self.assertEqual(conditions["ArnEquals"]["ec2:Vpc"], statements["SelectLabVpc"]["Resource"])
        for key, value in {"Project": "iacstack-lab", "Purpose": "aws-sg-validation"}.items():
            self.assertEqual(conditions["StringEquals"]["ec2:ResourceTag/" + key], value)
            self.assertEqual(statements["RequireLabTagsAtCreation"]["Condition"]["StringEquals"]["aws:RequestTag/" + key], value)
        self.assertIn("--set server.enabled=false", commands)
        self.assertLess(commands.index('"destroy":true'), commands.index("Destroyed:Verified:Confirmed"))
        self.check_volume_cleanup(commands, "iacstack-manual-sg-state")


class ManualAdoption(unittest.TestCase):
    def test_manual_pvc_state_survives_the_workflow(self):
        for lab, template, request, pvc in (
            ("kind-lab", "quickstart-manual.yaml", "quickstart-stack.yaml", "iacstack-kind-state"),
            ("eks-lab", "quickstart-pvc.yaml", "quickstart-pvc-stack.yaml", "iacstack-manual-sg-state"),
        ):
            with self.subTest(lab=lab):
                stack = yaml.safe_load((ROOT / lab / request).read_text())
                source = stack["spec"]["sourceRef"]
                module = ROOT.parents[2] / source["path"] / "main.tf"
                self.assertIn('backend "local"', module.read_text())
                docs = list(yaml.safe_load_all((ROOT / lab / template).read_text()))
                state, = (doc for doc in docs if doc["kind"] == "PersistentVolumeClaim")
                self.assertEqual(state["metadata"]["name"], pvc)
                spec, = (doc["spec"] for doc in docs if doc["kind"] == "WorkflowTemplate")
                backend, = (v for v in spec["volumes"] if v.get("persistentVolumeClaim", {}).get("claimName") == pvc)
                self.assertNotIn(backend["name"], [v["metadata"]["name"] for v in spec["volumeClaimTemplates"]])
                steps = {t["name"]: t for t in spec["templates"]}
                preview, = steps["change"]["steps"][0][0]["arguments"]["artifacts"]
                self.assertEqual(preview["raw"]["data"], "{{inputs.parameters.text}}")
                for stage in ("plan", "apply"):
                    runner = steps[stage]["container"]
                    self.assertIn({"name": backend["name"], "mountPath": "/state"}, runner["volumeMounts"])
                    script = profile_script(steps[stage])
                    self.assertIn("revision=" + source["version"], script)
                    self.assertIn("module=" + source["path"], script)
                    self.assertIn(".intent.uid", script)
                    self.assertIn('"$saved_uid" == "$stack_uid"', script)
                    self.assertIn('state="$root/$stack_uid/terraform.tfstate"', script)
                    self.assertIn(f'{pvc}/platform-system/{stack["metadata"]["name"]}/$stack_uid/$volume_id', script)
                self.assertIn('-backend-config="path=$state"', profile_script(steps["plan"]))

    def test_alias_and_gate_share_the_managed_contract(self):
        for lab, values, name, template in (
            ("eks-lab", "controller-values.yaml", "manual-aws-sg", "quickstart-manual.yaml"),
            ("eks-lab", "quickstart-native.yaml", "iacstack-manual-aws-sg", "quickstart-pvc.yaml"),
            ("kind-lab", "quickstart-values.yaml", "iacstack-kind-review", "quickstart-manual.yaml"),
        ):
            with self.subTest(lab=lab, template=template):
                folder = ROOT / lab
                configuration = yaml.safe_load((folder / values).read_text())
                if configuration["workflows"]:
                    alias = next(item for item in configuration["workflows"] if item["name"] == name)
                    for feature in ("authorization", "controllerClaim", "reviewDigest"):
                        self.assertIs(alias["contract"][feature], True)
                    expected = alias["templateRef"]["name"]
                    mappings = set(alias["parameters"]["output"].values())
                else:
                    alias, = configuration["nativeWorkflows"]
                    self.assertEqual(set(alias), {"namespace", "serviceAccountName", "stackNamespace"})
                    expected = name
                    mappings = {"execution-progress", "execution-result", "execution-binding",
                                "approval-request", "authorization-request"}
                docs = yaml.safe_load_all((folder / template).read_text())
                flow, = (doc for doc in docs if doc["kind"] == "WorkflowTemplate")
                self.assertEqual(expected, flow["metadata"]["name"])
                self.assertEqual(alias["serviceAccountName"], flow["spec"]["serviceAccountName"])
                outputs = {param["globalName"] for step in flow["spec"]["templates"]
                           for param in step.get("outputs", {}).get("parameters", [])
                           if "globalName" in param}
                self.assertLessEqual(mappings, outputs)
                templates = {t["name"]: t for t in flow["spec"]["templates"]}
                pipeline = templates[flow["spec"]["entrypoint"]]
                change = next(s for group in pipeline["steps"] for s in group if s["name"] == "change")
                self.assertEqual(change["when"], "{{steps.plan.outputs.parameters.plan-action}} == apply")
                self.assertIn("iacstack result --outcome NoChanges", profile_script(templates["plan"]))

                steps = [s for group in templates[change["template"]]["steps"] for s in group]
                review, gate, authorize, apply = steps
                self.assertEqual(review["name"], "review")
                self.assertEqual(gate["arguments"]["parameters"], [{
                    "name": "iacstack-approval-request", "value": "{{steps.review.outputs.parameters.envelope}}"
                }])
                decision, = templates[gate["template"]]["outputs"]["parameters"]
                self.assertEqual(decision["name"], "approval")
                self.assertEqual(decision["valueFrom"], {"supplied": {}, "default": "Reject"})
                self.assertEqual(authorize["template"], "authorize")
                self.assertEqual(apply["when"], "{{steps.manual-approval.outputs.parameters.approval}} == Approve")
                self.assertEqual(apply["arguments"]["parameters"], [
                    {"name": "token", "value": "{{inputs.parameters.token}}"}
                ])
                script = profile_script(templates[apply["template"]])
                claim = script.index('iacstack authorization claim --token "$TOKEN"')
                self.assertRegex(script[:claim], r'\[\[ "\$\((plan_)?token\)" == "\$TOKEN" \]\]')
                self.assertRegex(script[claim:], r" apply (?:-lock-timeout=\S+ )?-input=false")
                self.assertIn("iacstack result --outcome Verified", script[claim:])

    def test_runner_claim_permissions(self):
        for relative in ("consumer/workflow.yaml", "kind-lab/quickstart-manual.yaml", "eks-lab/runner-rbac.yaml"):
            with self.subTest(path=relative):
                docs = list(yaml.safe_load_all((ROOT / relative).read_text(encoding="utf-8")))
                roles = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Role"}
                claims = [r for r in roles.values() if r["metadata"]["namespace"] == "platform-system"]
                self.assertTrue(claims)
                for role in claims:
                    read, create = role["rules"]
                    self.assertEqual(read["resources"], ["iacstacks"])
                    self.assertEqual(read["verbs"], ["get"])
                    if relative == "consumer/workflow.yaml":
                        self.assertNotIn("resourceNames", read)
                    else:
                        self.assertTrue(read["resourceNames"])
                    self.assertEqual(create, {
                        "apiGroups": ["iacstack.io"], "resources": ["iacstackclaims"], "verbs": ["create"]
                    })
                for binding in (d for d in docs if d["kind"] == "RoleBinding"):
                    role = roles[binding["roleRef"]["name"]]
                    self.assertEqual(role["metadata"]["namespace"], binding["metadata"]["namespace"])

    def test_public_runners_match_published_installation(self):
        version = PUBLISHED.removeprefix("v")
        for lang in ("", ".pt-br"):
            page = ROOT.parents[1] / f"content/docs/getting-started/install-cli{lang}.md"
            self.assertIn("{{< install-091 >}}", page.read_text())
            locale = lang.lstrip(".") or "en"
            self.assertEqual(yaml.safe_load((ROOT.parents[1] / f"i18n/{locale}.yaml").read_text())["iac_version"], CURRENT)
        for path in ROOT.rglob("*.yaml"):
            for tag in re.findall(r"ghcr.io/iacstack/iacstack-runner-(?:terraform|opentofu):v([^\s]+)", path.read_text(encoding="utf-8")):
                directory = path.relative_to(ROOT).parts[0]
                expected = directory[1:] if directory in ("v0.9.1", CURRENT) else version
                self.assertEqual(tag, expected, str(path))

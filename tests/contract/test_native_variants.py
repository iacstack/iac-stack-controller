"""Standalone PVC workflows. These checks never apply a manifest or invoke a provider."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

import yaml


SITE = Path(__file__).resolve().parents[2] / "website"
DOCS = SITE / "content/docs"
EXAMPLES = SITE / "static/examples"


def load_lab(env, variant):
    path = EXAMPLES / f"{env}-lab"
    workflow_file = path / f"{variant}-pvc.yaml"
    objects = list(yaml.safe_load_all(workflow_file.read_text(encoding="utf-8")))
    workflow, = [o for o in objects if o["kind"] == "WorkflowTemplate"]
    stack = yaml.safe_load((path / f"{variant}-pvc-stack.yaml").read_text(encoding="utf-8"))
    templates = {t["name"]: t for t in workflow["spec"]["templates"]}
    return objects, workflow, stack, templates


class NativeVariants(unittest.TestCase):
    def test_pvc_contract(self):
        for env in ("kind", "eks"):
            for variant in ("direct", "opa"):
                with self.subTest(env=env, variant=variant):
                    objects, workflow, stack, templates = load_lab(env, variant)
                    self.assertNotIn("ConfigMap", [o["kind"] for o in objects])
                    self.assertEqual(stack["spec"]["workflowRef"]["name"], workflow["metadata"]["name"])
                    pvc, = [o for o in objects if o["kind"] == "PersistentVolumeClaim"]
                    self.assertEqual(workflow["spec"]["volumes"][0]["persistentVolumeClaim"]["claimName"],
                                     pvc["metadata"]["name"])
                    config = "quickstart-values.yaml" if env == "kind" else "quickstart-native.yaml"
                    profile, = yaml.safe_load((EXAMPLES / f"{env}-lab" / config).read_text())["nativeWorkflows"]
                    self.assertEqual(profile["namespace"], workflow["metadata"]["namespace"])
                    self.assertEqual(profile["serviceAccountName"], workflow["spec"]["serviceAccountName"])
                    self.assertEqual(profile["stackNamespace"], stack["metadata"]["namespace"])
                    revision = stack["spec"]["sourceRef"]["version"]
                    self.assertRegex(revision, r"^[a-f0-9]{40}$")
                    for name in ("plan", "apply"):
                        script = templates[name]["container"]["args"][0]
                        self.assertIn("revision=" + revision, script)
                        self.assertIn("module=" + stack["spec"]["sourceRef"]["path"], script)
                        self.assertIn('git -C /workspace/source rev-parse HEAD', script)
                    apply = templates["apply"]["container"]["args"][0]
                    self.assertLess(apply.index('[[ "$(plan_token)" == "$TOKEN" ]]'),
                                    apply.index("iacstack authorization claim"))
                    self.assertLess(apply.index("iacstack authorization claim"), apply.index(" apply -lock-timeout"))
                    for template in templates.values():
                        container = template.get("container", {})
                        if container.get("command") == ["bash", "-c"] and sys.platform != "win32":
                            subprocess.run(["bash", "-n"], input=container["args"][0], text=True, check=True)
                        for group in template.get("steps", []):
                            for step in group:
                                target = templates[step["template"]]
                                required = {p["name"] for p in target.get("inputs", {}).get("parameters", [])
                                            if "default" not in p}
                                provided = {p["name"] for p in step.get("arguments", {}).get("parameters", [])}
                                self.assertTrue(required <= provided, step)
                    plan = templates["plan"]["container"]["args"][0]
                    routes = {s["template"]: s.get("when") for group in templates["pipeline"]["steps"] for s in group}
                    if variant == "direct":
                        self.assertIn("iacstack authorization request", plan)
                        self.assertIn("iacstack result --outcome NoChanges", plan)
                        self.assertEqual(routes["apply"], "{{steps.plan.outputs.parameters.plan-action}} == apply")
                        self.assertNotIn("approval", templates)
                    else:
                        self.assertNotIn("authorization request", plan)
                        self.assertIn("website/static/examples/consumer/policies", plan)
                        self.assertIn("--fail", templates["policy"]["container"]["args"])
                        self.assertTrue(templates["policy"]["container"]["volumeMounts"][0]["readOnly"])
                        self.assertEqual(routes["apply"], "{{steps.policy.outputs.result}} == AutoApply")
                        self.assertEqual(routes["change"], "{{steps.policy.outputs.result}} == RequireApproval")
                        route = templates["route"]["container"]["args"][0]
                        self.assertIn("Deny) iacstack result --outcome Blocked --reason PolicyDenied", route)
                        self.assertIn('AutoApply) iacstack authorization request --token "$TOKEN"', route)
                        self.assertIn("--review-file /workspace/review.txt", templates["announce"]["container"]["args"][0])
                        self.assertIn("== Approve", templates["change"]["steps"][-1][0]["when"])

    def test_variant_guides(self):
        for env in ("kind", "eks"):
            for variant, page in (("direct", "direct-apply"), ("opa", "opa-governance")):
                with self.subTest(env=env, variant=variant):
                    def script(suffix):
                        text = (DOCS / f"{env}-labs/{page}{suffix}.md").read_text(encoding="utf-8")
                        return "\n".join(re.findall(r"```bash\n(.*?)```", text, re.S))
                    commands = script("")
                    self.assertEqual(commands, script(".pt-br"))
                    version = "v" + yaml.safe_load(
                        (SITE.parent / "charts/iacstack-controller/Chart.yaml").read_text())["version"]
                    self.assertNotRegex(commands, r"(?m)^(REF|LAB)=")
                    if env == "eks":
                        setup = (DOCS / "eks-labs/_index.md").read_text(encoding="utf-8")
                        self.assertEqual(re.findall(r"(?m)^REF=(.+)$", setup), [version])
                        self.assertIn("/$REF/website/static/examples/eks-lab", setup)
                        base = "$LAB"
                        self.assertNotRegex(commands, r"\$(?:ARGO_)?NS\b")
                        self.assertIn("STACK_UID=", commands)
                    else:
                        # The manual quickstart no longer exports variables for other labs.
                        self.assertNotRegex(commands, r"\$(?:REF|VERSION|LAB)\b")
                        base = f"https://raw.githubusercontent.com/iacstack/iac-stack-controller/{version}/website/static/examples/kind-lab"
                    self.assertNotRegex(commands, r"prepare\.sh|configmap|\.html|git clone|kustomize|argo node")
                    self.assertIn(f"{base}/{variant}-pvc-stack.yaml", commands)
                    self.assertIn(f"{base}/{variant}-pvc.yaml", commands)
                    if sys.platform != "win32":
                        subprocess.run(["bash", "-n"], input=commands, text=True, check=True)

    @unittest.skipUnless(shutil.which("jq"), "jq needed to exercise the actual saved-plan projection")
    def test_policy_inputs(self):
        for env in ("kind", "eks"):
            plan = load_lab(env, "opa")[3]["plan"]["container"]["args"][0]
            query = plan.split('--argjson code "$status" \'')[1].split("' > /workspace/policy-input")[0]

            def project(changes, expected, op="apply", code=2, veto="default", deletes=0):
                data = {"resource_changes": changes}
                command = ["jq", "-e", "--arg", "op", op, "--arg", "veto", veto, "--argjson", "code", str(code), query]
                actual = json.loads(subprocess.check_output(command, input=json.dumps(data).encode()))
                self.assertEqual(actual, {"operation": op, "mode": expected, "deletes": deletes, "plan_exit": code})

            project([], "manual", code=0)
            project([], "deny", code=0, veto="deny")
            project([{"change": {"actions": ["delete"]}}], "manual", op="destroy", deletes=1)
            if env == "kind":
                meta = {"name": "hello-stack", "namespace": "iacstack-quickstart",
                        "annotations": {"message": "Hello from Kind"}}
                after = {"metadata": [meta], "automount_service_account_token": False}
                r = {"address": "kubernetes_service_account_v1.example", "change": {"actions": ["create"], "after": after}}
                project([r], "auto")
                project([r], "deny", veto="deny")
                meta["annotations"]["message"] = "Reviewed in Kind"
                project([r], "manual")
                after["automount_service_account_token"] = True
                project([r], "deny")
            else:
                after = {"name": "iacstack-lab-manual-sg", "tags": {"Project": "iacstack-lab", "Purpose": "aws-sg-validation"}}
                r = {"type": "aws_security_group", "change": {"actions": ["create"], "after": after}}
                project([r], "manual")
                project([r, r], "deny")
                before = {**after, "tags": {**after["tags"], "Purpose": "external"}}
                r["change"].update(actions=["update"], before=before)
                project([r], "auto")
                r["change"]["after_unknown"] = {"ingress": True}
                project([r], "manual")
                r["change"]["after_unknown"] = {}
                after["ingress"] = [{}]
                project([r], "manual")


if __name__ == "__main__":
    unittest.main()

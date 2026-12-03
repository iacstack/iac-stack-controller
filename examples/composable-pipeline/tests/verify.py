"""Offline tests for the explicit Workflows, backend, and saved-plan guard."""
import json
from hashlib import sha256
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class ReferenceTests(unittest.TestCase):
    def test_explicit_workflows_and_packaging(self):
        bundle = list(yaml.safe_load_all(subprocess.check_output(["kubectl", "kustomize", ROOT], text=True)))
        workflows = {d["metadata"]["name"]: d for d in bundle if d["kind"] == "WorkflowTemplate"}
        configmaps = {d["metadata"]["name"]: d for d in bundle if d["kind"] == "ConfigMap"}
        values = yaml.safe_load((ROOT / "controller-values.yaml").read_text())
        self.assertEqual(len(workflows), 5)
        self.assertEqual(len(configmaps), 3)
        self.assertTrue(all(cm["immutable"] for cm in configmaps.values()))
        flags = [False, True, True, True, True]
        names = ["direct", "manual", "opa", "checkov", "combined"]
        for alias, lab, authorization in zip(values["workflows"], names, flags, strict=True):
            self.assertEqual(alias["name"], f"compose-{lab}")
            self.assertEqual(alias["contract"]["authorization"], authorization)
            source = yaml.safe_load((ROOT / lab / "workflow.yaml").read_text())
            w = workflows[alias["templateRef"]["name"]]["spec"]
            stack = yaml.safe_load((ROOT / lab / "stack.yaml").read_text())
            self.assertEqual(stack["spec"]["workflowRef"]["name"], alias["name"])
            self.assertEqual(set(stack["spec"]["inputs"]), {"message"})
            self.assertEqual(w["volumeClaimGC"]["strategy"], "OnWorkflowCompletion")
            self.assertNotIn("templateRef", str(w))
            self.assertNotIn("artifacts", str(w))
            templates = {t["name"]: t for t in w["templates"]}
            src_templates = {t["name"]: t for t in source["spec"]["templates"]}
            script_volume = next(v["configMap"] for v in w["volumes"] if v["name"] == "lab-scripts")
            paths = {i["key"]: i["path"] for i in script_volume["items"]}
            self.assertEqual(set(paths), set(configmaps[script_volume["name"]]["data"]))
            self.assertEqual(paths["execution-context.sh"], "helpers/execution-context.sh")
            self.assertNotIn("route.sh", paths)
            for name, t in templates.items():
                if "steps" in t:
                    self.assertEqual(t["steps"], src_templates[name]["steps"])
                    self.assertTrue(all(step["template"] in templates for group in t["steps"] for step in group))
                c = t.get("container", {})
                if c.get("envFrom"):
                    settings = configmaps[c["envFrom"][0]["configMapRef"]["name"]]["data"]
                    self.assertEqual(settings["IACSTACK_BACKEND"], "kubernetes")
                    self.assertIn("IACSTACK_S3_PREFIX", settings)
                args = c.get("args", [])
                if args and args[0].startswith("/lab/scripts/"):
                    self.assertEqual(paths[Path(args[0]).name], Path(args[0]).name)
            pipeline = [group[0] for group in templates["pipeline"]["steps"]]
            self.assertEqual([s["name"] for s in pipeline[:3]], ["validate", "plan", "no-changes"])
            self.assertTrue(pipeline[-1]["when"].endswith("== 2"))
            self.assertTrue(pipeline[2]["when"].endswith("== 0"))
            if authorization:
                apply_approved = templates["apply-approved"]["steps"]
                self.assertEqual([group[0]["name"] for group in apply_approved], ["authorize", "apply"])
                self.assertEqual(apply_approved[0][0]["arguments"], apply_approved[1][0]["arguments"])
            self.assertEqual("checkov" in templates, lab in ("checkov", "combined"))
            self.assertEqual("opa" in templates, lab in ("opa", "combined"))
            if "checkov" in templates:
                scan = [g[0] for g in templates["scan-change"]["steps"]]
                self.assertEqual([s["name"] for s in scan[:2]], ["checkov", "scanner-blocked"])
                self.assertIn(" == Pass", scan[-1]["when"])
            if "opa" in templates:
                gates = [g[0] for g in templates["governed-change"]["steps"]]
                self.assertEqual([g["name"] for g in gates],
                                 ["opa", "invalid-policy-result", "policy-denied", "review", "apply-approved"])
                self.assertIn("RequireApproval", gates[-2]["when"])
                self.assertIn("AutoApply", gates[-1]["when"])
            if "approval" in templates:
                review = [g[0] for g in templates["review"]["steps"]]
                self.assertIn("!= Approve", review[-2]["when"])
                self.assertIn("== Approve", review[-1]["when"])
                self.assertEqual(templates["approval"]["outputs"]["parameters"][0]["valueFrom"]["default"],
                                 "Reject")

    def test_s3_backend_binding_and_init_contract(self):
        script = r"""
source "$1"
stack=compose-manual
source_dir=/mock
module=module
IAC_ENGINE=terraform
terraform() { printf '%s\n' "$@"; }
configure_backend
printf '%s\n' "$binding"
init_backend
"""
        result = subprocess.run(["bash", "-euc", script, "_", ROOT / "scripts/helpers/backend.sh"],
                                env=os.environ | {"IACSTACK_BACKEND": "s3", "IACSTACK_S3_BUCKET": "platform-state",
                                                  "IACSTACK_S3_REGION": "us-east-1", "IACSTACK_S3_PREFIX": "labs/team"},
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.splitlines(), [
            "s3:us-east-1:platform-state:" + sha256(b"labs/team/compose-manual/terraform.tfstate").hexdigest(),
            "init", "-input=false", "-backend-config=bucket=platform-state", "-backend-config=region=us-east-1",
            "-backend-config=key=labs/team/compose-manual/terraform.tfstate", "-backend-config=encrypt=true",
            "-backend-config=use_lockfile=true",
        ])

    def test_second_role_requires_first(self):
        o = subprocess.run(["bash", "-euc", 'source "$1"; authenticate', "_", ROOT / "scripts/helpers/auth.sh"],
                           env=os.environ | {"ASSUME_ROLE_FIRST": "", "ASSUME_ROLE_SECOND": "arn:aws:iam::000000000001:role/test"},
                           capture_output=True)
        self.assertNotEqual(o.returncode, 0)

    def test_role_chaining_is_process_local_and_ordered(self):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "aws"
            fake.write_text("""#!/usr/bin/env bash
set -eu
printf '%s %s\n' "$4" "${AWS_ACCESS_KEY_ID:-runner}" >> "$TRACE"
case "$4" in
 */first) id=FirstSession ;;
 */second) id=SecondSession ;;
 *) exit 2 ;;
esac
printf '{"Credentials":{"AccessKeyId":"%s","SecretAccessKey":"secret","SessionToken":"token"}}' "$id"
""")
            fake.chmod(0o700)
            env = os.environ | {"PATH": f"{d}:{os.environ['PATH']}", "WORKFLOW": "test",
                                "TRACE": str(Path(d) / "trace")}
            env.pop("AWS_ACCESS_KEY_ID", None)
            env.pop("AWS_SECRET_ACCESS_KEY", None)
            env.pop("AWS_SESSION_TOKEN", None)
            no_aws = 'source "$1"; authenticate; test -z "${AWS_ACCESS_KEY_ID:-}"'
            subprocess.run(["bash", "-euc", no_aws, "_", str(ROOT / "scripts/helpers/auth.sh")], env=env, check=True)
            self.assertFalse(Path(env["TRACE"]).exists())
            first = "arn:aws:iam::000000000001:role/first"
            second = "arn:aws:iam::000000000002:role/second"
            for chain, expected in [("", "FirstSession"), (second, "SecondSession")]:
                e = env | {"ASSUME_ROLE_FIRST": first, "ASSUME_ROLE_SECOND": chain, "EXPECTED": expected}
                r = subprocess.run(["bash", "-euc", 'source "$1"; authenticate; test "$AWS_ACCESS_KEY_ID" = "$EXPECTED"',
                                    "_", str(ROOT / "scripts/helpers/auth.sh")], env=e, check=True, capture_output=True)
                self.assertNotIn(b"secret", r.stdout + r.stderr)
            self.assertEqual(Path(env["TRACE"]).read_text().splitlines(),
                             [f"{first} runner", f"{first} runner", f"{second} FirstSession"])

    def test_missing_or_stale_plan_does_not_reach_apply(self):
        with tempfile.TemporaryDirectory() as d:
            temp = Path(d)
            w = temp / "work"
            src = w / "source"
            module = "website/static/examples/quickstart/module"
            (src / module).mkdir(parents=True)
            plan = w / "change.plan"
            plan.write_bytes(b"reviewed plan")
            scripts = temp / "scripts"
            scripts.mkdir()
            paths = {"/workspace": str(w), "/tmp/": str(temp) + "/"}
            (scripts / "helpers").mkdir()
            for filename in ("helpers/execution-context.sh", "helpers/backend.sh", "helpers/auth.sh", "authorize.sh", "apply.sh"):
                (scripts / filename).write_text(re.sub(
                    r"/workspace|/tmp/", lambda m: paths[m.group()], (ROOT / "scripts" / filename).read_text()))
            revision = "a" * 40
            intent_hash = "b" * 64
            fixture = {
                "intentHash": intent_hash,
                "intent": {"stack": "compose-direct", "operation": "apply",
                           "sourceRef": {"repository": "https://github.com/iacstack/iac-stack-controller.git",
                                         "path": module, "version": revision},
                           "inputs": {"message": "hello"}},
            }
            (temp / "intent").write_text(json.dumps(fixture))
            commands = {
                "iacstack": 'if [[ "$*" == "intent read" ]]; then cat "$MOCK_INTENT"; else echo "iacstack $*" >> "$TRACE"; fi',
                "git": 'printf "%s\n" "$REVISION"',
                "terraform": 'echo "terraform $*" >> "$TRACE"',
            }
            for name, body in commands.items():
                f = temp / name
                f.write_text("#!/usr/bin/env bash\nset -euo pipefail\n" + body + "\n")
                f.chmod(0o700)
            trace = temp / "trace"
            env = os.environ | {
                "PATH": f"{temp}:{os.environ['PATH']}", "IAC_ENGINE": "terraform",
                "WORKFLOW": "mock", "MOCK_INTENT": str(temp / "intent"),
                "TRACE": str(trace), "REVISION": revision, "ASSUME_ROLE_FIRST": "", "ASSUME_ROLE_SECOND": "",
                "AUTHORIZATION_ENABLED": "true",
            }
            missing = subprocess.run(["bash", scripts / "authorize.sh"], env=env | {"TOKEN": ""}, capture_output=True)
            self.assertNotEqual(missing.returncode, 0)
            self.assertFalse(trace.exists())
            use = [sha256(plan.read_bytes()).hexdigest(), revision, "kind:iacstack-quickstart/compose-direct",
                   intent_hash, "terraform"]
            token = sha256(("\n".join(use) + "\n").encode()).hexdigest()
            env["TOKEN"] = token
            plan.write_bytes(b"modified after approval")
            blocked = subprocess.run(["bash", scripts / "apply.sh"], env=env, capture_output=True)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertNotIn("terraform apply", trace.read_text() if trace.exists() else "")
            self.assertNotIn("authorization claim", trace.read_text() if trace.exists() else "")
            plan.write_bytes(b"reviewed plan")
            subprocess.run(["bash", scripts / "apply.sh"], check=True, env=env)
            accepted = trace.read_text()
            self.assertLess(accepted.index("authorization claim"), accepted.index("terraform apply"))
            self.assertIn(str(plan), accepted)


if __name__ == "__main__":
    unittest.main()

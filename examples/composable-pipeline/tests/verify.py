"""Offline tests for the renderer, role helper, and fail-closed routing."""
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
    def generate(self, out, *args):
        subprocess.run([sys.executable, str(ROOT / "render.py"), "--out", str(out), *args], check=True)
        return list(yaml.safe_load_all((out / "workflows.yaml").read_text()))

    def test_reference_recipes_and_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            docs = self.generate(out)
            names = ["direct", "manual", "opa", "checkov", "combined"]
            values = yaml.safe_load((out / "controller-values.yaml").read_text())
            self.assertEqual([w["name"] for w in values["workflows"]], [f"compose-{name}" for name in names])
            self.assertEqual([w["contract"]["authorization"] for w in values["workflows"]],
                             [False, True, True, True, True])
            checkov_roles = next(d for d in docs if d["kind"] == "Role")
            self.assertNotIn("compose-direct", checkov_roles["rules"][1]["resourceNames"])
            self.assertTrue(all(cm["immutable"] for cm in docs if cm["kind"] == "ConfigMap"))
            by_name = {d["metadata"]["name"]: d for d in docs if d["kind"] == "WorkflowTemplate"}
            validation = {}
            for name in names:
                wf = by_name[f"iacstack-compose-{name}"]
                seq = [node[0] for node in wf["spec"]["templates"][0]["steps"]]
                validation[name] = [s["name"] for s in seq if s["name"] not in {"route", "authorize"}]
                self.assertEqual(wf["spec"]["volumeClaimGC"]["strategy"], "OnWorkflowCompletion")
                self.assertNotIn("artifacts", json.dumps(wf))
                stack = yaml.safe_load((out / f"compose-{name}.yaml").read_text())
                self.assertEqual(set(stack["spec"]["inputs"]), {"message"})
                self.assertEqual(stack["spec"]["workflowRef"]["name"], f"compose-{name}")
                self.assertNotIn("policyProfiles", json.dumps(stack))
            self.assertEqual(validation["direct"], ["validate", "plan", "apply"])
            self.assertEqual(validation["manual"], ["validate", "plan", "approval", "apply"])
            for name, security in [("opa", ["opa"]), ("checkov", ["checkov"]), ("combined", ["checkov", "opa"])]:
                self.assertEqual([s for s in validation[name] if s != "approval"],
                                 ["validate", "plan", *security, "apply"])
            baseline = next(n for n in by_name if n.startswith("iacstack-compose-blocks-"))
            report_docs = self.generate(out, "--report", "--engine", "terraform", "--runner-image", "runner:test")
            block = next(d for d in report_docs if d["metadata"]["name"].startswith("iacstack-compose-blocks-"))
            self.assertNotEqual(block["metadata"]["name"], baseline)
            plan = next(t for t in block["spec"]["templates"] if t["name"] == "plan")
            self.assertEqual(plan["outputs"]["artifacts"], [
                {"name": "plan-review", "path": "/tmp/plan.html", "archive": {"none": {}}}
            ])

    def test_each_stage_has_its_own_entrypoint(self):
        with tempfile.TemporaryDirectory() as directory:
            docs = self.generate(Path(directory), "--managed-approval")
            bundle = next(d for d in docs if d["metadata"]["name"].startswith("iacstack-compose-scripts-"))
            block = next(d for d in docs if d["metadata"]["name"].startswith("iacstack-compose-blocks-"))
            expected = {stage: f"{stage}.sh" for stage in
                        ("validate", "plan", "apply", "opa", "route", "authorize", "approval-request")}
            expected["checkov"] = "checkov.py"
            self.assertNotIn("stages.sh", bundle["data"])
            workflows = [d for d in docs if d["metadata"]["name"].startswith("iacstack-compose-")
                         and d["kind"] == "WorkflowTemplate" and d is not block]
            self.assertEqual(len(workflows), 5)
            for workflow in workflows:
                volume = next(v for v in workflow["spec"]["volumes"] if v["name"] == "lab-scripts")
                items = {i["key"]: i["path"] for i in volume["configMap"]["items"]}
                self.assertEqual(set(items), set(bundle["data"]))
                self.assertEqual(items["auth.sh"], "helpers/auth.sh")
                self.assertEqual(items["execution-context.sh"], "helpers/execution-context.sh")
                for filename in expected.values():
                    self.assertEqual(items[filename], filename)
            for stage in block["spec"]["templates"]:
                name = stage["name"]
                filename = expected.pop(name)
                self.assertIn(filename, bundle["data"])
                self.assertEqual(stage["container"]["args"][0], f"/lab/scripts/{filename}")
                self.assertTrue(any(m["mountPath"] == "/lab/scripts" and m["readOnly"]
                                    for m in stage["container"]["volumeMounts"]))
            self.assertEqual(expected, {})

    def test_all_recipes_can_select_isolated_s3_state(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            default = self.generate(out)
            flags = ("--backend", "s3", "--s3-bucket", "platform-state", "--s3-region", "us-east-1",
                     "--s3-prefix", "labs/isolated-cluster")
            s3 = self.generate(out, *flags)
            block = lambda docs: next(d for d in docs if d["metadata"]["name"].startswith("iacstack-compose-blocks-"))
            self.assertNotEqual(block(default)["metadata"]["name"], block(s3)["metadata"]["name"])
            workflows = [d for d in s3 if d["kind"] == "WorkflowTemplate" and d["spec"].get("entrypoint")]
            self.assertEqual(len(workflows), 5)
            self.assertTrue(all(t["templateRef"]["name"] == block(s3)["metadata"]["name"]
                                for w in workflows for t in w["spec"]["templates"][0]["steps"][0]))
            stages = {t["name"]: t for t in block(s3)["spec"]["templates"]}
            for stage in ("validate", "plan", "apply"):
                env = {e["name"]: e["value"] for e in stages[stage]["container"]["env"]}
                self.assertEqual([env[k] for k in ("IACSTACK_BACKEND", "IACSTACK_S3_BUCKET", "IACSTACK_S3_REGION",
                                                  "IACSTACK_S3_PREFIX")],
                                 ["s3", "platform-state", "us-east-1", "labs/isolated-cluster"])
                self.assertNotIn("AWS_SECRET_ACCESS_KEY", env)
            for disallowed in (("--backend", "s3"), ("--s3-bucket", "platform-state"),
                               (*flags[:-1], "labs/../cluster")):
                result = subprocess.run([sys.executable, str(ROOT / "render.py"), "--out", str(out), *disallowed],
                                        capture_output=True)
                self.assertNotEqual(result.returncode, 0)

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
        o = subprocess.run([sys.executable, str(ROOT / "render.py"), "--out", "/unused",
                            "--second-role", "arn:aws:iam::000000000001:role/test"], capture_output=True)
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

    def test_blocked_and_stale_plans_do_not_reach_apply(self):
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
            for filename in ("helpers/execution-context.sh", "helpers/backend.sh", "helpers/auth.sh", "route.sh", "authorize.sh", "apply.sh"):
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
                "PLAN_EXIT": "2", "SECURITY_DECISION": "Block", "POLICY_DECISION": "AutoApply", "MANUAL": "false",
            }
            subprocess.run(["bash", scripts / "route.sh"], check=True, env=env)
            self.assertEqual((temp / "decision").read_text().strip(), "Deny")
            env |= {"DECISION": "Deny", "APPROVAL": "Reject", "TOKEN": "unused", "AUTHORIZATION_ENABLED": "true"}
            subprocess.run(["bash", scripts / "authorize.sh"], check=True, env=env)
            self.assertEqual((temp / "apply-request").read_text().strip(), "none")
            self.assertNotIn("authorization request", trace.read_text())
            use = [sha256(plan.read_bytes()).hexdigest(), revision, "kind:iacstack-quickstart/compose-direct",
                   intent_hash, "terraform"]
            token = sha256(("\n".join(use) + "\n").encode()).hexdigest()
            env["TOKEN"] = token
            plan.write_bytes(b"modified after approval")
            blocked = subprocess.run(["bash", scripts / "apply.sh"], env=env, capture_output=True)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertNotIn("terraform apply", trace.read_text())
            self.assertNotIn("authorization claim", trace.read_text())
            plan.write_bytes(b"reviewed plan")
            subprocess.run(["bash", scripts / "apply.sh"], check=True, env=env)
            accepted = trace.read_text()
            self.assertLess(accepted.index("authorization claim"), accepted.index("terraform apply"))
            self.assertIn(str(plan), accepted)


if __name__ == "__main__":
    unittest.main()

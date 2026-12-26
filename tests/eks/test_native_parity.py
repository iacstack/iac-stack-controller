"""Offline only. No AWS, Docker, GitHub, or Kubernetes calls."""

from pathlib import Path
import os
import sys
import tempfile
import unittest
import shutil
import subprocess
import signal
import time
import textwrap
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "suite"))
from rfc.infra import Infra, check_aws_attempt, pipeline, RECIPES, SHARED, stack_runs
from rfc.native_build import adapt, build
from run import ALL, CASES, native_segment

CANDIDATE = Path(os.environ.get("PARITY_CANDIDATE", "candidate"))


class Native(unittest.TestCase):
    def test_ondemand_matches_attempt_uids_through_native_annotations(self):
        def run(uid, stack="target", owner="a"):
            ann = {"iacstack.io/stack": stack, "iacstack.io/namespace": "lab", "iacstack.io/uid": owner}
            return {"metadata": dict(uid=uid, namespace="lab", annotations=ann)}

        items = [run("first"), run("second"), run("third"), run("other", stack="other")]
        items.append({"metadata": {"labels": {"iacstack.io/stack-name": "target"}}})
        self.assertEqual(stack_runs(items, "lab", "target", "a"), {"first", "second", "third"})
        for bad in (run("first"), run("new", owner="replacement")):
            with self.assertRaises(AssertionError):
                stack_runs(items + [bad], "lab", "target", "a")

    def test_named_native_retests_keep_original_order_and_exclude_unexecuted_cases(self):
        full = CASES["tekton-native"]
        self.assertEqual(native_segment(full, "tekton-native", None), full)
        self.assertEqual(native_segment(full, "tekton-native", "tekton-apply"), ("apply-interruption",))
        tail = native_segment(full, "tekton-native", "tekton-tail")
        self.assertEqual((len(tail), tail[0]), (12, "policy-gate"))
        self.assertEqual(full[:12] + ("apply-interruption",) + tail, full)
        self.assertEqual(native_segment(full, "tekton-native", "tekton-requests"), tail[2:])
        with self.assertRaises(AssertionError):
            native_segment(full, "full", "tekton-tail")
        with self.assertRaises(AssertionError):
            native_segment(full, "tekton-native", "other")

    def test_image_checks_runtime_account_after_private_staging(self):
        recipe = (HERE / "rfc/native.Dockerfile").read_text()
        setup, runtime = recipe.split("USER 10001:10001")
        self.assertIn("-type f -exec chmod 0444", setup)
        self.assertIn("-type d -exec chmod 0555", setup)
        self.assertIn("test -r /runner/execute.py", runtime)
        self.assertIn("test ! -w /runner/execute.py", runtime)
        self.assertNotIn("USER root", runtime)

    def test_policy_denial_cannot_contain_mutation(self):
        # A native True is valid only for an explicit plan denial without apply.
        pr = {
            "status": {"conditions": [{"status": "True"}], "childReferences": [{"pipelineTaskName": "plan"}]}
        }
        plan = {"status": {"results": [{"name": "decision", "value": "Deny"}]}}
        subject = SimpleNamespace(pr=lambda run: pr, child=lambda *a: (plan, {}))
        Infra.refused(subject, {"result": "ReconcileBlocked"})
        with self.assertRaises(AssertionError):
            Infra.refused(subject, {"result": "Ready"})
        pr["status"]["childReferences"].append({"pipelineTaskName": "apply"})
        with self.assertRaises(AssertionError):
            Infra.refused(subject, {"result": "ReconcileBlocked"})

    def test_check_requires_the_bound_identity(self):
        p = {"metadata": {"uid": "a"}, "status": {"childReferences": [{"pipelineTaskName": "check"}]}}
        pod = {"spec": {"serviceAccountName": "checker", "automountServiceAccountToken": False}}
        subject = SimpleNamespace(lab=SimpleNamespace(get=lambda *a: p), child=lambda *a: ({}, pod))
        check = {"workflowUID": "a", "workflow": "w", "engine": "tekton"}
        Infra.read_only(subject, check)
        with self.assertRaises(AssertionError):
            Infra.read_only(subject, check | {"workflowUID": "b"})
        pod["spec"]["automountServiceAccountToken"] = True
        with self.assertRaises(AssertionError):
            Infra.read_only(subject, check)

    def test_inventory(self):
        self.assertTrue(set(SHARED) <= set(ALL))
        self.assertEqual(CASES["tekton-native"][: len(ALL)], ALL)
        self.assertEqual(len(set(CASES["tekton-native"])), 25)
        self.assertNotIn("upgrade", CASES["tekton-native"])
        self.assertEqual(CASES["full"], ALL)
        workflow = (HERE.parents[1] / ".github/workflows/eks-homologation.yml").read_text()
        self.assertIn("tekton-native", workflow)
        self.assertIn("github.ref == 'refs/heads/test/alpha3-eks-homologation'", workflow)
        self.assertIn("environment: aws-e2e", workflow)
        self.assertEqual(len(ALL), 15)
        self.assertEqual(set(ALL) - set(SHARED) - set(RECIPES), {"approval-guards", "policy-gate"})
        self.assertIn('python3 tests/eks/candidate.py >> "$GITHUB_ENV"', workflow)
        self.assertIn("ref: ${{ env.EKS_CANDIDATE_SHA }}", workflow)
        self.assertEqual(workflow.count("EKS_CANDIDATE_SHA:"), 1)

    def test_adaptation_requires_matching_reference(self):
        with self.assertRaises(ValueError):
            adapt("")

    def test_workflow_excludes_argo_bootstrap(self):
        script = (HERE / "prepare-test.sh").read_text()
        start = script.index('if [[ "$EKS_TEST_SUITE" != tekton-native ]]')
        end = script.index("prepare_begin registry-login")
        self.assertIn("prepare_begin argo-rollout", script[start:end])
        self.assertNotIn("helm upgrade", script[end:])

    @unittest.skipUnless(
        (CANDIDATE / "examples/tekton/terraform.yaml").exists(), "set PARITY_CANDIDATE to pinned source"
    )
    def test_all_profiles_no_mutable_retries(self):
        template = (CANDIDATE / "examples/tekton/terraform.yaml").read_text()
        for engine in ["terraform", "tofu"]:
            lab = SimpleNamespace(
                ns="fixture",
                bucket="lab",
                region="us-east-1",
                s3prefix="session/state/run",
                prefix="session",
                vpc="vpc-abcdef",
                run_id="run",
                session="fixture",
                engine=engine,
                account="123456789012",
            )
            for recipe in RECIPES:
                spec = pipeline(template, lab, recipe, "image")["spec"]
                self.assertNotIn("workspaces", spec)
                self.assertNotIn("finally", spec)
                plan, gate, apply = spec["tasks"]
                self.assertEqual(gate["taskRef"]["kind"], "IaCStackApprovalGate")
                marker = "iacstack-contract-role"
                for task in (plan, gate, apply):
                    values = [p["value"] for p in task["params"] if p["name"] == marker]
                    self.assertEqual(values, ["v1." + task["name"]] if recipe == "aws" else [])
                if recipe == "aws":
                    self.assertEqual(len(gate["params"]), 2)
                    self.assertEqual(apply["runAfter"], ["approval"])
                    self.assertNotIn("taskSpec", gate)
                    for task in (gate, apply):
                        self.assertIn(dict(name="plan-id", value="$(tasks.plan.results.plan-id)"),
                                      task["params"])
                    self.check_aws_receipts(spec)
                for task in (plan, apply):
                    self.assertNotIn("retries", task)
                    declared = [p["type"] for p in task["taskSpec"]["params"] if p["name"] == marker]
                    self.assertEqual(declared, ["string"] if recipe == "aws" else [])
                    (step,) = task["taskSpec"]["steps"]
                    env = {x["name"]: x["value"] for x in step["env"]}
                    self.assertEqual(env["PROFILE"], engine)
                    self.assertEqual(env["IACSTACK_BACKEND"], "s3")
                    self.assertEqual(env["IACSTACK_S3_PREFIX"], lab.s3prefix)
                    self.assertNotIn("AWS_SECRET_ACCESS_KEY", env)
        with self.assertRaises(AssertionError):
            pipeline(template, lab, "unregistered", "image")

    def check_aws_receipts(self, spec):
        pr = dict(metadata=dict(uid="run"), spec=dict(pipelineSpec=spec))
        gate = dict(workflowUID="run", preview=dict(workflowUID="run"), nodeID="g")
        pending = dict(workflowUID="run", sequence=1, approval=gate, children=dict(plan="p", approval="g"))
        done = dict(workflowUID="run", sequence=1, children=dict(plan="p", approval="g", apply="a"))
        check_aws_attempt(pr, pending, done)
        for delta in (dict(workflowUID="other"), dict(sequence=2),
                      dict(children=dict(done["children"], plan="other")),
                      dict(children=dict(done["children"], apply="g"))):
            with self.assertRaises(AssertionError):
                check_aws_attempt(pr, pending, dict(done, **delta))

    @unittest.skipUnless(
        (CANDIDATE / "examples/tekton/terraform.yaml").exists(), "set PARITY_CANDIDATE to pinned source"
    )
    def test_group_termination_is_forwarded_to_the_interrupted_engine_once(self):
        # Simulate Tekton sending SIGTERM to its entire step process group.
        source = adapt((CANDIDATE / "examples/tekton/execute.py").read_text())
        code = source.split('        os.environ["TOKEN"] = token')[1].split('    (results / "result")')[0]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "engine").write_text("""#!/usr/bin/env python3
import signal,sys,time
from pathlib import Path
def stop(sig,frame):
    Path("signal").write_text(str(sig))
    sys.exit(1)
signal.signal(signal.SIGINT,stop)
signal.signal(signal.SIGTERM,stop)
Path("running").touch()
time.sleep(10)
""")
            (root / "engine").chmod(0o700)
            (root / "apply.sh").write_text(
                "set -eu\nmodule=tests/eks/suite/interruption\nIAC_ENGINE=./engine\nplan=test\n" +
                (HERE / "suite/interruption/forward.sh").read_text())
            runner = """import subprocess
from pathlib import Path
scripts=Path(".")
source={"path":"tests/eks/suite/interruption"}
def require(ok):
    if not ok: raise SystemExit(2)
""" + textwrap.dedent(code)
            with subprocess.Popen([sys.executable, "-c", runner], cwd=root, start_new_session=True) as step:
                deadline = time.monotonic() + 5
                while not (root / "running").exists() and time.monotonic() < deadline:
                    time.sleep(.025)
                self.assertTrue((root / "running").exists())
                os.killpg(step.pid, signal.SIGTERM)
                self.assertEqual(step.wait(timeout=5), 2)
            self.assertEqual((root / "signal").read_text(), str(signal.SIGINT))

    @unittest.skipUnless(
        (CANDIDATE / "examples/tekton/terraform.yaml").exists(), "set PARITY_CANDIDATE to pinned source"
    )
    def test_candidate_hooks_and_shell(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(CANDIDATE / "examples/composable-pipeline/scripts", root / "scripts")
            shutil.copy(CANDIDATE / "examples/tekton/execute.py", root)
            shutil.copy(HERE / "suite/interruption/forward.sh", root)
            previous = os.getcwd()
            try:
                os.chdir(root)
                build()
                source = Path("execute.py").read_text()
                self.assertLess(
                    source.index('transport("get-object")'), source.index("require(plan_id() == token)")
                )
                self.assertIn('"--if-none-match","*"', source)
                self.assertIn('"/lab/policy-gate/evaluate.sh"', source)
                for script in root.rglob("*.sh"):
                    subprocess.run(["bash", "-n", script], check=True)
            finally:
                os.chdir(previous)

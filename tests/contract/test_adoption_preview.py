"""Offline invariants for the preview. No cluster or cloud credentials."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[2]
EX = ROOT / "website/static/examples/adoption"
V1 = ROOT / "examples/orchestration/v1"
PROFILES = ("argo-s3", "tekton-s3", "tekton-pvc")


def load(name):
    return yaml.safe_load((EX / (name + ".yaml")).read_text())


def containers(doc):
    spec = doc["spec"]
    if "templates" in spec:
        return [t["container"] for t in spec["templates"] if "container" in t]
    return [s for t in spec["tasks"] if "taskSpec" in t for s in t["taskSpec"]["steps"]]


def recipe(c):
    return json.loads(next(e["value"] for e in c["env"] if e["name"] == "RECIPE"))


class Preview(unittest.TestCase):
    def test_native_profiles(self):
        for profile in PROFILES:
            engine, backend = profile.split("-")
            doc = load(profile)
            cfg = recipe(containers(doc)[0])
            values = load(profile + "-values")
            native, = values["nativeWorkflows"]
            self.assertFalse(values["controller"]["watchAllNamespaces"])
            self.assertEqual(native["namespace"], doc["metadata"]["namespace"])
            self.assertEqual(native["serviceAccountName"], cfg["serviceAccount"])
            self.assertEqual(native["engine"], engine)
            self.assertEqual(cfg["backend"]["kind"], backend)
            self.assertEqual(cfg["preset"], "manual-approval")
            self.assertEqual(load(backend+"-intent")["spec"]["workflowRef"]["name"], doc["metadata"]["name"])
            access = list(yaml.safe_load_all((EX/(profile+"-access.yaml")).read_text()))
            self.assertIn(cfg["workClaim"], [x["metadata"]["name"] for x in access if x["kind"]=="PersistentVolumeClaim"])
            self.assertIn({"apiGroups":["iacstack.io"],"resources":["iacstackclaims"],"verbs":["create"]},
                          [r for a in access if a["kind"]=="Role" for r in a["rules"]])
            self.assertNotRegex(json.dumps(doc), r"security-group|vpc_id|examples/|terraform-aws|aws-sg|LAB_|inline bootstrap")
            for c in containers(doc):
                self.assertEqual(recipe(c), cfg)
                self.assertEqual(c["command"][:-1], ["python3","-I","-B","/opt/iacstack/checkout.py"])
                self.assertEqual(c["image"],cfg["runnerImage"])
                self.assertTrue(c["securityContext"]["runAsNonRoot"])

    def test_approval_is_mandatory(self):
        stages = {t["name"]:t for t in load("argo-s3")["spec"]["templates"]}
        self.assertEqual(stages["approval"]["inputs"]["parameters"][0]["default"], "Reject")
        self.assertIn("== Approve", stages["review-plan"]["steps"][-1][0]["when"])
        self.assertEqual([a["template"] for g in stages["commit-plan"]["steps"] for a in g], ["authorize","apply"])
        for profile in PROFILES[1:]:
            plan,gate,apply=load(profile)["spec"]["tasks"]
            self.assertEqual([plan["name"],gate["name"],apply["name"]], ["plan","approval","apply"])
            self.assertIn("approval",json.dumps(apply))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        kit = Path(temp.name)
        shutil.copytree(ROOT/"references/adoption/guard",kit/"guard")
        (kit/"workflow").mkdir()
        for name in ("governed.py","workflow/runner.py","workflow/policy.py"):
            shutil.copy(V1/name,kit/name)
        catalog = {"public-roots":dict(repository="https://github.com/iacstack/iac-stack-controller.git",
                                      modules=["references/adoption/security-group"]),
                   "other":dict(repository="https://example.org/other.git",modules=["module"])}
        (kit/"workflow/platform.json").write_text(json.dumps(catalog))
        spec = importlib.util.spec_from_file_location("guard",kit/"guard/runner.py")
        self.guard = importlib.util.module_from_spec(spec)
        with patch.object(sys,"path",sys.path.copy()), patch.dict(sys.modules):
            spec.loader.exec_module(self.guard)
        self.cfg=recipe(containers(load("argo-s3"))[0])
        self.cfg["scripts"]["revision"]="b"*40
        stack=load("s3-intent")
        self.intent=dict(namespace="platform-system",stack=stack["metadata"]["name"],
                         sourceRef=stack["spec"]["sourceRef"],inputs=dict(account_id="123456789012",vpc_id="vpc-example",region="us-east-1"))
        self.scope={k:self.cfg[k] for k in ("backend","engine","tool","serviceAccount","name")}

    def test_two_roots_and_rejected_substitutions(self):
        bindings=set()
        for intent in (self.intent,dict(self.intent,sourceRef=dict(repository="other",path="module",version="a"*40),
                                        inputs=dict(label="007",enabled=False,size=0))):
            approved=copy.deepcopy(dict(self.scope,**intent))
            req=dict(intent=dict(intent,operation="apply",uid="stack"))
            self.guard.check(self.cfg,req,approved)
            cfg=self.guard.standard
            _,rev,key,binding=cfg.target(self.cfg,req)
            bindings.add(binding)
            self.assertTrue(cfg.backend(self.cfg["backend"],key)["s3"]["use_lockfile"])
            self.guard.check(self.cfg,dict(req,binding=binding,pinnedReference=rev),approved)
            for change in (dict(binding="wrong"),dict(pinnedReference="c"*40)):
                with self.assertRaises(ValueError):
                    self.guard.check(self.cfg,dict(req,**change),approved)
            for path in ("../outside","unapproved"):
                bad=dict(req["intent"],sourceRef=dict(intent["sourceRef"],path=path))
                with self.assertRaises(ValueError):
                    self.guard.check(self.cfg,dict(intent=bad),dict(approved,sourceRef=bad["sourceRef"]))
            for change in (dict(namespace="other"),dict(inputs={"size":"0"}),dict(stack="other")):
                with self.assertRaises(ValueError):
                    self.guard.check(self.cfg,dict(intent=dict(req["intent"],**change)),approved)
        self.assertEqual(len(bindings),2)

    def test_attempt_and_review_binding(self):
        r=self.guard.standard
        plan=self.guard.KIT/"plan"
        plan.write_bytes(b"original")
        req=dict(workflow="run",intentHash="intent")
        def token(uid, review):
            return r.plan_id(self.cfg,req,uid,"state",plan,review)
        first=token("one",b"review")
        self.assertNotEqual(first,token("two",b"review"))
        self.assertNotEqual(first,token("one",b"different"))
        plan.write_bytes(b"different")
        self.assertNotEqual(first,token("one",b"review"))

    def test_plan_entry_point_without_infrastructure(self):
        r = self.guard.standard
        for index, intent in enumerate((self.intent, dict(self.intent,
                sourceRef=dict(repository="other", path="module", version="a"*40),
                inputs=dict(label="007", enabled=False, size=0)))):
            root = self.guard.KIT / str(index)
            folder = root / intent["sourceRef"]["path"]
            folder.mkdir(parents=True)
            (root/"work").mkdir()
            req = dict(intent=dict(intent, uid="uid", operation="apply"),
                       intentHash="intent", workflow="run")
            (self.guard.KIT/"approved.json").write_text(json.dumps(dict(self.scope, **intent)))
            calls = []

            def fake_tool(*args, **kw):
                calls.append(args[1])
                if args[1] == "version":
                    return b'{"terraform_version":"1.17.2"}', 0
                if args[1] == "plan":
                    Path(args[-1].split("=", 1)[1]).write_bytes(b"synthetic")
                    return b"", 2
                return b'{"resource_changes":[]}', 0

            def checkout(source, role):
                self.assertEqual(role, "module")
                self.assertEqual(source["revision"], intent["sourceRef"]["version"])
                return root

            execute = r.run
            def isolated(cfg, phase, checkout):
                execute(cfg, phase, checkout, work_root=root/"work", outputs=root)

            with patch.dict("os.environ", WORKFLOW="run", IACSTACK_WORKFLOW_UID="uid"), \
                    patch.object(r, "cli", return_value=json.dumps(req)), \
                    patch.object(r, "call", side_effect=fake_tool), patch.object(r, "run", isolated):
                self.guard.run(self.cfg, "plan", checkout)
            self.assertEqual(calls, ["version", "init", "validate", "plan", "show"])
            self.assertEqual((root/"route").read_text(), "RequireApproval")
            variables, = root.glob("work/*/uid/inputs.json")
            self.assertEqual(json.loads(variables.read_text()), intent["inputs"])

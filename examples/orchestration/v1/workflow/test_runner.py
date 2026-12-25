import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import runner
from policy import evaluate, EvaluationError, decision, digest, unique


class Local(unittest.TestCase):
    def test_backends(self):
        cfg=dict(kind="s3",bucket="lab-state",region="us-east-1",prefix="test")
        a,b=(runner.backend(cfg,key)["s3"] for key in ["one","two"])
        self.assertNotEqual(a["key"],b["key"])
        self.assertTrue(a["use_lockfile"] and a["encrypt"])
        self.assertNotIn("role_arn",a)

    def test_offline_plan(self):
        for tool,version in (("terraform","1.17.2"),("opentofu","1.13.11")):
            with self.subTest(tool=tool),tempfile.TemporaryDirectory() as folder:
                root=Path(folder)
                base=root/"checkout"
                path="examples/orchestration/v1/workflow/module"
                shutil.copytree(runner.HERE/"module",base/path)
                for name in ("work","state","outputs"):
                    (root/name).mkdir()
                cfg=dict(engine="argo",tool=tool,toolVersion=version,backend=dict(kind="pvc"),
                         preset="manual-approval",scripts={"revision":"b"*40},recipe="v1")
                i=dict(stack="example",uid="stack",namespace="lab",generation=1,operation="apply",
                       revisionAnnotation="",deleting=False,inputs=dict(label="007",enabled=False,size=0),
                       sourceRef=dict(repository="iacstack-reference",path=path,version="a"*40))
                h=runner.fingerprint(i)
                req=dict(workflow="example-"+h[:16]+"-1",intentHash=h,intent=i)
                env=dict(INTENT=json.dumps(req),WORKFLOW=req["workflow"],IACSTACK_WORKFLOW_UID="lab-uid",
                         PATH=os.environ["PATH"],HOME=folder)
                def cli(*args):
                    if args[:2]==("authorization","claim"):
                        raise RuntimeError("OfflineStop")
                    return runner.call("iacstack","--output-dir",root/"outputs",*args)[0]
                def exercise(phase):
                    runner.run(cfg,phase,lambda source,name:base,root/"work",root/"state",root/"outputs")
                with patch.dict(os.environ,env,clear=True),patch.object(runner,"cli",cli):
                    exercise("plan")
                    out=root/"outputs"
                    self.assertEqual((out/"route").read_text(),"RequireApproval")
                    self.assertEqual(json.loads((out/"resolved-source").read_bytes())["reference"],"a"*40)
                    os.environ["PLAN_ID"]=(out/"plan-id").read_text()
                    cfg["scripts"]["revision"]="c"*40
                    with self.assertRaisesRegex(ValueError,"ProposalChanged"):
                        exercise("authorize")
                    cfg["scripts"]["revision"]="b"*40
                    exercise("authorize")
                    self.assertTrue((out/"authorization-request").is_file())
                    (base/path/"iacstack-backend.tf.json").unlink()
                    with self.assertRaisesRegex(RuntimeError,"OfflineStop"):
                        exercise("apply")
                    with self.assertRaisesRegex(ValueError,"InspectTarget"):
                        exercise("apply")
                    self.assertFalse((out/"execution-result").exists())

    def test_invalid_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"data"
            p.write_bytes(b"{}")
            s=digest(p)
            d=dict(action="Allow",reason="Checked",context_digest=s,policy_digest=s)
            r=dict(schema_version="1",evaluation_status="completed",profile="basic",plan_digest=s,
                   summary=dict(rules_evaluated=1,rules_indeterminate=0),
                   policy_source={"git_revision":"a"*40},deployment_decision=d)
            def read(x):
                return decision(json.dumps(x),p,p,p,"basic","a"*40)
            self.assertEqual(read(r),"Allow")
            for change in [dict(deployment_decision=None),dict(plan_digest="changed"),dict(profile="other"),
                           dict(deployment_decision=dict(d,action="Unknown")),dict(evaluation_status="error"),
                           dict(deployment_decision=dict(d,policy_digest="old")),dict(policy_source={}),
                           dict(summary=dict(rules_evaluated=2,rules_indeterminate=1))]:
                with self.assertRaises(EvaluationError):
                    read(dict(r,**change))
            with self.assertRaises(EvaluationError):
                unique([("action","Deny"),("action","Allow")])

    @unittest.skipUnless(os.getenv("GATE_FIXTURES"),"Optional pinned Gate checkout")
    def test_published_gate(self):
        root=Path(os.environ["GATE_FIXTURES"]).resolve(strict=True)
        pin="8f089017af714b4181af9b10e01b05e517fa3ba3"
        self.assertEqual(subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip(),pin)
        policy=dict(config="policy-gate.yaml",profile="basic",deploy="examples/deployment/deploy.rego",revision=pin)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"plan.json"
            for fixture,env,want in (("pass","uat","Allow"),("pass","production","RequireApproval"),("fail","uat","Deny")):
                shutil.copyfile(root/"testdata"/("plan-"+fixture+".json"),p)
                got=evaluate(root,policy,p,env,"apply")
                self.assertEqual(got,want)
                print(fixture,env,got)
            with self.assertRaises(EvaluationError):
                evaluate(root,dict(policy,profile="unregistered"),p,"uat","apply")

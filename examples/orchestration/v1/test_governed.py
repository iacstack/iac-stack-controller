import sqlite3
import hashlib
from datetime import datetime, timezone
import envelopes
import shutil
import tempfile
from pathlib import Path
import unittest

from governed import Registration, Journal, inspect, fingerprint
from local_ports import Sandbox
from provider_ports import Power
from runner import RECIPES, request


class LabAuthority:
    policy_result = "Allow"
    reviewed_plan = None
    fresh = True
    count = 0
    confirmed = False

    def current(self, attempt, reg):
        return self.fresh

    def policy(self, plan):
        return self.policy_result

    def reviewed(self, attempt, plan):
        return plan == self.reviewed_plan

    def claim(self, attempt, plan, reg):
        self.count += 1
        return ("local-epoch", plan)

    def closed(self, attempt, plan, reg):
        return self.confirmed and self.reviewed_plan == plan


def scenario(recipe, profile="manual", engine="argo"):
    action, target, expected, scope = RECIPES[recipe]
    msg = request(recipe)
    action = "converge" if action == "plan" else action
    reg = Registration(recipe, target, scope+":"+target, msg["pinnedReference"], action,
                       expected, profile, engine)
    msg["intent"]["inputs"] = dict(action=action, target=target)
    msg["intentHash"] = fingerprint(msg["intent"])
    msg["workflow"] = recipe+"-"+msg["intentHash"][:16]+"-1"
    return reg, msg, engine+"-run"


class Sample:
    state = "absent"
    writes = 0
    lost = False
    change = True
    valid = True

    def read(self, reg):
        return self.state

    def prepare(self, reg):
        return "pinned"

    def matches(self, reg, artifact):
        return artifact == "pinned" and self.valid

    def apply(self, reg, artifact, fence):
        self.writes += 1
        if self.change:
            self.state = reg.expected
        if self.lost:
            raise TimeoutError()


class Governed(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)/"journal.db"

    def journal(self):
        j = Journal(self.path)
        self.addCleanup(j.db.close)
        return j

    def test_matrix(self):
        for recipe in RECIPES:
            for engine in ("argo","tekton"):
                for policy in ("direct","manual","conditional"):
                    with self.subTest(recipe=recipe, engine=engine, policy=policy):
                        reg, msg, uid = scenario(recipe, policy, engine)
                        uid += policy
                        port, auth, j = Sample(), LabAuthority(), self.journal()
                        p = inspect(reg, msg, uid, port)
                        auth.policy_result = "Deny"
                        with self.assertRaisesRegex(ValueError,"Denied"):
                            j.execute(reg,msg,uid,p,auth,port)
                        auth.policy_result = "RequireApproval" if policy=="conditional" else "Allow"
                        def save(key,plan,body):
                            return dict(uid="stored",workflowUID=key,sha256=hashlib.sha256(body).hexdigest())
                        doc=envelopes.plan(reg,msg,uid,p,auth,save,datetime.now(timezone.utc))
                        self.assertEqual(doc["decision"], "Allow" if policy=="direct" else "RequireApproval")
                        if policy != "direct":
                            gate=doc["signal"]["approval"] if engine=="tekton" else doc["approval-request"]
                            self.assertEqual(gate["planID"],p["planID"])
                            with self.assertRaisesRegex(ValueError,"ReviewRequired"):
                                j.execute(reg,msg,uid,p,auth,port)
                            auth.reviewed_plan = p["planID"]
                        self.assertEqual(auth.count,0)
                        result = j.execute(reg,msg,uid,p,auth,port)
                        self.assertEqual(result["outcome"],"Verified")
                        envelope=envelopes.completion(reg,msg,uid,result)
                        self.assertIn("result" if engine=="tekton" else "execution-result",envelope)
                        with self.assertRaises(ValueError):
                            envelopes.completion(reg,msg,"another",result)
                        print("combination",recipe,engine,policy,"Verified",flush=True)
                        self.assertEqual(self.journal().execute(reg,msg,uid,p,auth,port),result)
                        self.assertEqual((auth.count,port.writes),(1,1))

    def test_uncertain(self):
        reg, msg, uid = scenario("shell")
        port, auth, j = Sample(), LabAuthority(), self.journal()
        p = inspect(reg,msg,uid,port)
        auth.reviewed_plan = p["planID"]
        port.lost = True
        with self.assertRaises(TimeoutError):
            j.execute(reg,msg,uid,p,auth,port)
        after = self.journal()
        self.assertEqual(after.execute(reg,msg,uid,p,auth,port)["state"],"Unknown")
        with self.assertRaisesRegex(ValueError,"Unknown"):
            after.recover(reg,p,auth,port)
        other = Sample()
        alt = inspect(reg,msg,"another",other)
        auth.reviewed_plan = alt["planID"]
        with self.assertRaises(sqlite3.IntegrityError):
            after.execute(reg,msg,"another",alt,auth,other)
        auth.reviewed_plan, auth.confirmed = p["planID"], True
        self.assertEqual(after.recover(reg,p,auth,port)["outcome"],"Verified")
        self.assertEqual((port.writes,other.writes,auth.count),(1,0,1))

    def test_ambiguous(self):
        reg,msg,uid = scenario("custom")
        port,auth,j = Sample(), LabAuthority(), self.journal()
        p = inspect(reg,msg,uid,port)
        auth.reviewed_plan = p["planID"]
        port.valid = False
        with self.assertRaisesRegex(ValueError,"ArtifactMismatch"):
            j.execute(reg,msg,uid,p,auth,port)
        port.valid,port.change = True,False
        with self.assertRaisesRegex(ValueError,"Postcondition"):
            j.execute(reg,msg,uid,p,auth,port)
        self.assertEqual(j.execute(reg,msg,uid,p,auth,port)["state"],"Unknown")

    def test_local_tools(self):
        for recipe,tool in [("terraform","terraform"),("opentofu","tofu"),("shell","sh"),
                            ("ansible","ansible-playbook"),("custom","python3")]:
            with self.subTest(recipe=recipe), tempfile.TemporaryDirectory() as work:
                if not shutil.which(tool):
                    self.skipTest("missing "+tool)
                reg,msg,uid = scenario(recipe)
                auth,j = LabAuthority(),self.journal()
                port = Sandbox(work,reg,lambda r,a,f:f==("local-epoch",auth.reviewed_plan))
                proposal = inspect(reg,msg,uid,port)
                auth.reviewed_plan = proposal["planID"]
                first = j.execute(reg,msg,uid,proposal,auth,port)
                self.assertEqual(first["outcome"], "Verified")
                p2 = inspect(reg,msg,"second",port)
                second = j.execute(reg,msg,"second",p2,auth,port)
                self.assertEqual(second["outcome"], "NoChanges")
                self.assertEqual(first["outputs"]["sha256"], second["outputs"]["sha256"])
                self.assertNotEqual(first["outputs"]["workflowUID"], second["outputs"]["workflowUID"])
                self.assertEqual(auth.count,1)
                if port.tool:
                    retired=port.retire()
                    msg["intent"].update(operation="destroy",inputs=dict(target=reg.target,action=retired.action))
                    msg["intentHash"]=fingerprint(msg["intent"])
                    msg["workflow"]=recipe+"-"+msg["intentHash"][:16]+"-2"
                    last=inspect(retired,msg,"last",port)
                    with self.assertRaisesRegex(ValueError,"ReviewRequired"):
                        j.execute(retired,msg,"last",last,auth,port)
                    auth.reviewed_plan=last["planID"]
                    self.assertEqual(j.execute(retired,msg,"last",last,auth,port)["outcome"],"Verified")
                    self.assertEqual(port.read(retired),"absent")

    def test_provider_doubles(self):
        for recipe in ("aws-cli","azure-cli"):
            reg,msg,uid = scenario(recipe)
            auth, j = LabAuthority(),self.journal()
            cfg = dict(vm=reg.target,account="a",region="region-a",subscription="s",tenant="t",
                       group="group",uid="vm-id",tag="allowed")
            state = ["running"]
            def call(args):
                if "get-caller-identity" in args:
                    return {"Account":"a"}
                if "describe-instances" in args:
                    return {"Reservations":[{"Instances":[dict(InstanceId=reg.target,
                        Tags=[dict(Key="iacstack-enrollment",Value="allowed")],State=dict(Name=state[-1]))]}]}
                if "account" in args:
                    return dict(tenantId="t",id="s")
                if "show" in args:
                    return dict(id="/subscriptions/s/resourceGroups/group/providers/Microsoft.Compute/virtualMachines/"+reg.target,
                                vmId="vm-id",powerState="VM "+state[-1])
                self.assertIn(args[2],("stop-instances","stop","start-instances","start"))
                state.append("stopped" if args[2].startswith("stop") else "running")
            port=Power(call,{reg.binding:cfg},lambda r,a,f:f==("local-epoch",auth.reviewed_plan))
            field = "account" if recipe=="aws-cli" else "subscription"
            old,cfg[field] = cfg[field],"wrong"
            with self.assertRaises(ValueError):
                inspect(reg,msg,uid,port)
            cfg[field]=old
            p = inspect(reg,msg,uid,port)
            auth.reviewed_plan=p["planID"]
            self.assertEqual(j.execute(reg,msg,uid,p,auth,port)["outcome"],"Verified")
            self.assertEqual(state,["running","stopped"])
            from dataclasses import replace
            reg=replace(reg,action="start",expected="running")
            msg["intent"]["inputs"]["action"]="start"
            msg["intentHash"]=fingerprint(msg["intent"])
            msg["workflow"]=recipe+"-"+msg["intentHash"][:16]+"-2"
            p=inspect(reg,msg,"restore",port)
            with self.assertRaisesRegex(ValueError,"ReviewRequired"):
                j.execute(reg,msg,"restore",p,auth,port)
            auth.reviewed_plan=p["planID"]
            self.assertEqual(j.execute(reg,msg,"restore",p,auth,port)["outcome"],"Verified")
            self.assertEqual(state,["running","stopped","running"])

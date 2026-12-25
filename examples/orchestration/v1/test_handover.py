import tempfile
import unittest
from pathlib import Path
from handover import Owners, snapshot
from governed import Journal, inspect
from test_governed import scenario, LabAuthority, Sandbox


class Handover(unittest.TestCase):
    def test_return(self):
        for tool in ("terraform","opentofu"):
            with self.subTest(tool=tool), tempfile.TemporaryDirectory() as lab:
                work = Path(lab)/"state"
                work.mkdir()
                reg,msg,uid = scenario(tool)
                auth = LabAuthority()
                port = Sandbox(work,reg,lambda r,a,f:f==("local-epoch",auth.reviewed_plan))
                j=Journal(Path(lab)/"receipt.db")
                proposal=inspect(reg,msg,uid,port)
                auth.reviewed_plan=proposal["planID"]
                self.assertEqual(j.execute(reg,msg,uid,proposal,auth,port)["outcome"],"Verified")
                start=snapshot(port)
                previous=Owners(Path(lab)/"owners.db")
                new=Owners(Path(lab)/"owners.db")
                previous.enroll(port)
                with self.assertRaisesRegex(ValueError,"DrainRequired"):
                    previous.transfer(port,"legacy",1,False)
                self.assertEqual(previous.transfer(port,"legacy",1,True),("controller",2))
                with self.assertRaisesRegex(ValueError,"NoLease"):
                    previous.reserve(port,"legacy",1)
                new.reserve(port,"controller",2)
                with self.assertRaisesRegex(ValueError,"Unresolved"):
                    new.transfer(port,"controller",2,True)
                p=inspect(reg,msg,"controller-attempt",port)
                result=j.execute(reg,msg,"controller-attempt",p,auth,port)
                self.assertEqual(result["outcome"],"NoChanges")
                new.confirm_unchanged(port,"controller",2,True)
                self.assertEqual(new.transfer(port,"controller",2,True),("legacy",3))
                self.assertEqual(snapshot(port),start)
                self.assertEqual(auth.count,1)
                for conn in (j,previous,new):
                    conn.db.close()

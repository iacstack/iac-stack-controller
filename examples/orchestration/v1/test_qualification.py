import unittest
from qualification import LOADS, METRICS, transition, review_curve, platform, web, adoption


def upgrade():
    snapshot=dict.fromkeys(("legacy","typed","queue","attempt","review","claim","receipt"),"h")
    active=["crd","controller","cli","runner","backstage","stack-mcp"]
    return dict(active=active,writers=["cli"],typedPresent=True,ownershipChanged=False,uncertain=False,
                before=snapshot,after=snapshot.copy(),
                components={k:dict(digest="a"*64,version="sample",typedReader=True) for k in active})


def sample(engine):
    incidents={}
    for key,mid in (("A",["scheduled-detected","still-divergent","approved"]),
                    ("B",["event-detected","rejected","new-proposal","approved"]),
                    ("C",["window-blocked","window-open","policy-allowed"])):
        steps=["vm-ready","agent-healthy","nginx-ready","http-confirmed"]+mid+["claimed","repaired","http-confirmed"]
        incidents[key]=[dict(step=s,uid=key+str(i),target="opaque",engine=engine,path="linux-web/v1",
                             confirmed=True,status=200,bodyMatched=True,proposal="old" if s=="rejected" else "new",
                             effect={"vm-ready":"provision","repaired":"repair"}.get(s,"none"))
                        for i,s in enumerate(steps)]
    sources=[dict(id=name,mode="Continuous",ready=True,repository=repo,path=path,release="v1",
                  revision=pin*40,reviewed=pin*40)
             for name,pin,repo,path in (("compute","a","terraform-infra","aws/ec2"),
                ("agents","b","ansible-automation","playbooks/install-agents"),
                ("nginx","c","platform-scripts","operations/configure-nginx"))]
    return dict(offering="linux-web-server@v1",engine=engine,incidents=incidents,
                tenant="payments",ordersDenied=True,inventoryRef="opaque",sources=sources,
                procedure=dict(phase="Idle",effects=0))


class Review(unittest.TestCase):
    def test_web(self):
        for engine in ("argo","tekton"):
            r=sample(engine)
            self.assertEqual(web(r),"ConsistentSample")
            r["incidents"]["A"][-1]["status"]=503
            with self.assertRaisesRegex(ValueError,"HTTP"):
                web(r)

    def test_transition(self):
        r=upgrade()
        self.assertEqual(transition(r),"CompatibleSet")
        r["components"]["backstage"]["typedReader"]=False
        with self.assertRaisesRegex(ValueError,"KeepCompatibleReaders"):
            transition(r)
        r["typedPresent"]=False
        self.assertEqual(transition(r),"DisableTypedWrites")
        r["after"]["claim"]="changed"
        with self.assertRaisesRegex(ValueError,"Continuity"):
            transition(r)

    def test_platform(self):
        ids=dict(workflowUID="w",reservation="r",claim="c")
        for placement in ("kind-core","kind-integrated","eks"):
            u=upgrade()
            if placement=="kind-core":
                for client in ("backstage","stack-mcp"):
                    u["active"].remove(client)
                    del u["components"][client]
            r=dict(placement=placement,engine="argo",ownedLab=True,cleaned=True,budgetClosed=True,
                   clients=[] if placement=="kind-core" else ["backstage","stack-mcp"],
                   accountRef="owned",targetRef="lab",interruptions=["loss"],cleanupReceipt="removed",
                   iamReview="scoped",cost=0,upgrade=u,leader=dict(lost=1,elected=3,resumed=5,safe=9,human=12,
                   before=ids,after=ids.copy(),writes=1,closure="Confirmed",verified=True))
            self.assertEqual(platform(r)["recovery"],8)
            r["leader"]["writes"]=2
            with self.assertRaisesRegex(ValueError,"UnknownEffect"):
                platform(r)

    def test_curve(self):
        m=dict.fromkeys(METRICS,0)
        rows=[dict(profile=p,trial=i,engine="argo",tool="shell",placement=a,configuration="a"*64,
                   withinBudget=True,duplicateRisk=False,excessAdmitted=False,idle=m,warmup=m,trialMetrics=m,
                   queue=[1,2,3],completion=[2,3,4]) for p in LOADS for i in range(1,4) for a in ("dense","teams")]
        self.assertEqual(review_curve(rows)[0]["queue"],[2,3,3])
        with self.assertRaisesRegex(ValueError,"IncompleteCurve"):
            review_curve(rows[1:])
        rows[-1]["excessAdmitted"]=True
        with self.assertRaisesRegex(ValueError,"Overflow"):
            review_curve(rows)

    def test_people(self):
        rows=[dict(person=p,stage=s,baseline=1,elapsed=1,edits=1,assists=0,repeats=1,interventions=0,
                   cleanRepeat=True,predict=True,identify=True,adapt=True,recover=True)
              for p in ("one","two") for s in ("install","migration","second")]
        self.assertEqual(adoption(rows),"CompleteSample")
        with self.assertRaisesRegex(ValueError,"Participants"):
            adoption(rows[:-1])

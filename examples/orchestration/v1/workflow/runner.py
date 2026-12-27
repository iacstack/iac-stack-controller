"""Entry point for the pinned Argo and Tekton templates. All paths are private to the runner."""
import base64
import fcntl
import json
import os
from pathlib import Path
import re
from contextlib import contextmanager
import subprocess
import sys
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from governed import encode, fingerprint, require
from policy import evaluate


@contextmanager
def stage(name):
    try:
        yield
    except Exception:
        print("Stopped during " + name, file=sys.stderr, flush=True)
        raise


def call(*cmd, cwd=None, payload=None, codes=(0,), timeout=180):
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, input=payload, timeout=timeout)
    require(result.returncode in codes, "ToolFailed")
    return result.stdout, result.returncode


def cli(*args):
    return call("iacstack", *args)[0]


def put(root, name, value):
    (root/name).write_bytes(value.encode() if isinstance(value,str) else encode(value))


def target(cfg, req):
    intent = req["intent"]
    source = intent["sourceRef"]
    platform = json.loads((HERE/"platform.json").read_bytes())[source["repository"]]
    require(source["path"] in platform["modules"], "ModuleNotApproved")
    revision = source["version"]
    require(re.fullmatch("[0-9a-f]{40}",revision) and req.get("pinnedReference",revision)==revision,
            "UnpinnedModule")
    require(intent["operation"] in ("apply","destroy"), "Operation")
    key = fingerprint([intent["namespace"],intent["uid"]])
    binding = fingerprint([cfg["backend"],key,cfg["tool"],platform["repository"],source["path"]])
    require(req.get("binding",binding)==binding, "BindingChanged")
    return platform,revision,key,binding


def backend(cfg,key,state_root=Path("/state")):
    if cfg["kind"]=="pvc":
        return {"local":{"path":str(state_root/key/"terraform.tfstate")}}
    require(cfg["kind"]=="s3","Backend")
    return {"s3":{"region":cfg["region"],"bucket":cfg["bucket"],
                  "key":cfg["prefix"]+"/"+key+"/terraform.tfstate",
                  "encrypt":True,"use_lockfile":True}}


def action_review(doc, operation, cfg, revision, action):
    # Never export values, addresses or provider diagnostics.
    counts={}
    for r in doc.get("resource_changes",[]):
        for verb in r["change"]["actions"]:
            require(verb in {"no-op","read","create","update","delete","forget"},"UnknownAction")
            counts[verb]=counts.get(verb,0)+1
    proof=dict(operation=operation,actions=counts,decision=action,module=revision,
               scripts=cfg["scripts"]["revision"],recipe=cfg["recipe"])
    if "policy" in cfg:
        proof.update(policy=cfg["policy"]["revision"],gate="v1.2.1",profile=cfg["policy"]["profile"])
    return encode(proof)


def plan_id(cfg,req,uid,binding,saved,review):
    return fingerprint([cfg,req["workflow"],req["intentHash"],uid,binding,
                        sha256(saved.read_bytes()).hexdigest(),sha256(review).hexdigest()])


def approval(token,review):
    put(Path("/tmp"),"review.txt",review.decode())
    cli("approval","request","--plan-id",token,"--artifact","plan","--ttl","1h",
        "--review-file","/tmp/review.txt")
    return json.loads(Path("/tmp/iacstack-approval-request").read_bytes())


def output_enabled(intent):
    return bool(intent.get("outputs")) and not intent.get("runRequest") and intent["operation"] == "apply"


def output_collection_args(intent, attempt):
    # Argo finish consumes the already-selected map from its own plan phase.
    if not output_enabled(intent):
        return []
    return ["--output-values-file", str(attempt / "selected-public-outputs.json")]


def cli_output_result(intent, iac, *args):
    if not output_enabled(intent):
        cli("execution","result", *args)
        return
    try:
        payload = iac("output", "-json")[0]
    except Exception:
        payload = b""
    # The CLI owns selection, sensitivity checks, native JSON typing and size
    # limits. Raw Terraform output bytes are never logged or written to disk.
    call("iacstack", "execution", "result", *args, "--collect-outputs", payload=payload)


def tekton(req,uid,binding,revision,route,token,review,output_values=None):
    signal=dict(workflow=req["workflow"],intentHash=req["intentHash"],uid=uid,
                binding=binding,reference=revision,decision=route)
    if route in ("Allow","RequireApproval"):
        # Same write-once sanitized preview contract as examples/tekton/execute.py.
        metadata=dict(name="review-"+req["workflow"],annotations={
            "iacstack.io/run-uid":uid,"iacstack.io/plan-id":token})
        obj=dict(apiVersion="v1",kind="Secret",immutable=True,metadata=metadata,
                 data=dict(plan=base64.b64encode(review).decode()))
        receipt=call("kubectl","create","-f","-","-o","jsonpath={.metadata.uid}",payload=encode(obj))[0]
        require(receipt,"NoReviewReceipt")
        signal.update(planID=token,reviewDigest=sha256(review).hexdigest(),secretUID=receipt.decode())
        if route=="RequireApproval":
            signal["approval"]=approval(token,review)
    if route == "NoChanges" and output_values is not None:
        signal["outputValues"] = output_values
        if len(encode(signal)) > 2700:
            signal["outputValues"] = {"version": "v1", "state": "Unavailable"}
    require(len(encode(signal))<=2700,"SignalTooLarge")
    for k,v in (("signal",signal),("decision",route),("plan-id",token)):
        put(Path("/tekton/results"),k,v)


def run(cfg,phase,checkout,work_root=Path("/work"),state_root=Path("/state"),outputs=Path("/tmp"),results=Path("/tekton/results")):
    uid=os.environ["IACSTACK_WORKFLOW_UID"]
    req=json.loads(cli("intent","read"))
    require(req["workflow"]==os.environ["WORKFLOW"] and re.fullmatch("[a-zA-Z0-9-]{1,128}",uid),"Identity")
    intent=req["intent"]
    src=intent["sourceRef"]
    op=intent["operation"]
    with stage("approved module and target resolution"):
        platform,revision,key,binding=target(cfg,req)
    provenance=["--detail","scriptsRevision="+cfg["scripts"]["revision"],"--detail","moduleRevision="+revision]
    if "policy" in cfg:
        provenance+=["--detail","policyRevision="+cfg["policy"]["revision"],"--detail","gateVersion=v1.2.1"]
    work=work_root/key
    work.mkdir(mode=0o700,exist_ok=True)
    with (work/"writer.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        attempt=work/uid
        if phase=="plan":
            attempt.mkdir(mode=0o700)
        saved=attempt/"change.plan"
        preview=attempt/"preview"
        token=os.environ.get("PLAN_ID","")
        if phase=="finish":
            route=(attempt/"route").read_text()
            require(route in ("Deny","NoChanges"),"UnknownRoute")
            cli("execution","result","--outcome","Blocked" if route=="Deny" else "NoChanges",
                "--reason","PolicyDenied" if route=="Deny" else "NoChanges",*provenance,
                *(output_collection_args(intent, attempt) if route=="NoChanges" else []))
            return
        if phase!="plan":
            review=preview.read_bytes()
            require(token==plan_id(cfg,req,uid,binding,saved,review),"ProposalChanged")
            require(not (attempt/"claimed").exists(),"InspectTarget")
        if phase=="authorize":
            require(json.loads(review)["decision"] in ("Allow","RequireApproval"),"Denied")
            cli("authorization","request","--token",token)
            return
        if phase=="review":
            require(json.loads(review)["decision"]=="RequireApproval","NotPending")
            approval(token,review)
            cli("execution","progress","--phase","Waiting",*provenance)
            return
        if phase=="reject":
            cli("execution","result","--outcome","Blocked","--reason","ApprovalRejected",*provenance)
            return
        require(phase in ("plan","apply"),"Phase")
        module=checkout(dict(repository=platform["repository"],revision=revision,
                             authRef=platform.get("authRef","")), "module")
        folder=(module/src["path"]).resolve(strict=True)
        require(folder.is_relative_to(module) and folder.is_dir(),"ModulePath")
        if cfg["backend"]["kind"]=="pvc":
            (state_root/key).mkdir(mode=0o700,exist_ok=True)
        with (folder/"iacstack-backend.tf.json").open("x") as f:
            json.dump({"terraform":{"backend":backend(cfg["backend"],key,state_root)}},f)
        variables=attempt/"inputs.json"
        if phase=="plan":
            put(attempt,"inputs.json",intent["inputs"])
        require(variables.read_bytes()==encode(intent["inputs"]),"InputChanged")
        tool={"terraform":"terraform","opentofu":"tofu"}[cfg["tool"]]
        def iac(*args,codes=(0,)):
            with stage(tool+" "+args[0]):
                return call(tool,*args,cwd=folder,codes=codes,timeout=1800)
        os.environ.update(TF_IN_AUTOMATION="true",CHECKPOINT_DISABLE="1")
        reported=json.loads(iac("version","-json")[0])
        require(reported["terraform_version"] == cfg["toolVersion"],"ToolVersion")
        iac("init","-input=false","-no-color","-lockfile=readonly")
        iac("validate","-no-color")
        options=["-input=false","-no-color","-detailed-exitcode","-var-file="+str(variables)]
        if op=="destroy":
            options.append("-destroy")
        if phase=="apply":
            require(json.loads(review)["decision"] in ("Allow","RequireApproval"),"Denied")
            require(token==plan_id(cfg,req,uid,binding,saved,review),"ProposalChanged")
            # Freeze on any ambiguous response. Only a fresh inspection may resolve it.
            with (attempt/"claimed").open("x") as f:
                f.write(token)
                f.flush()
                os.fsync(f.fileno())
            cli("authorization","claim","--token",token,"--timeout","2m")
            iac("apply","-input=false","-no-color",str(saved))
            iac("plan",*options)
            cli_output_result(intent,iac,"--outcome","Verified",*provenance)
            if cfg["engine"]=="tekton":
                (results/"result").write_bytes((outputs/"execution-result").read_bytes())
            return
        _,code=iac("plan",*options,"-out="+str(saved),codes=(0,2))
        data=iac("show","-json",str(saved))[0]
        doc=json.loads(data)
        require(doc.get("errored",False) is False and doc.get("complete",True) is True,"IncompletePlan")
        decision={"direct-apply":"Allow","manual-approval":"RequireApproval","policy-gate":None}[cfg["preset"]]
        if decision is None:
            pack=checkout(cfg["policy"],"policy")
            plan=attempt/"plan.json"
            plan.write_bytes(data)
            with stage("Policy Gate evaluation or decision validation"):
                decision=evaluate(pack,cfg["policy"],plan,platform["environment"],op)
        require(decision in ("Allow","Deny","RequireApproval"),"MissingDecision")
        review=action_review(doc,op,cfg,revision,decision)
        preview.write_bytes(review)
        route="NoChanges" if code==0 and op=="apply" and decision!="Deny" else decision
        token="none" if route in ("NoChanges","Deny") else plan_id(cfg,req,uid,binding,saved,review)
        print(review.decode(),flush=True)
        output_values = None
        if route == "NoChanges" and output_enabled(intent):
            cli_output_result(intent,iac,"--outcome","NoChanges")
            output_values = json.loads((outputs/"execution-result").read_bytes()).get("outputValues")
            if cfg["engine"]=="argo" and output_values and output_values.get("state")=="Collected":
                put(attempt,"selected-public-outputs.json",output_values["values"])
        if cfg["engine"]=="tekton":
            tekton(req,uid,binding,revision,route,token,review,output_values)
        else:
            cli("execution","binding","--reference",revision,"--binding",binding)
            put(outputs,"route",route)
            put(outputs,"plan-id",token)
            put(attempt,"route",route)

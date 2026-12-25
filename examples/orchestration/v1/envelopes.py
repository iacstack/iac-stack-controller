"""Engine result names for the lab profiles. No workflow or authority is created here."""
from dataclasses import asdict
from datetime import timedelta
from hashlib import sha256

from governed import identity, require, encode, fingerprint


def plan(reg, request, uid, proposal, authority, store_review, now):
    attempt = identity(reg, request, uid)
    require(proposal["registration"] == asdict(reg) and proposal["attempt"] == attempt and authority.current(attempt, reg), "Stale")
    require(fingerprint({k:v for k,v in proposal.items() if k!="planID"})==proposal["planID"], "PlanChanged")
    who = dict(workflow=request["workflow"], intentHash=request["intentHash"])
    resolved = dict(who, reference=reg.version, binding=reg.binding)
    decision = "NoChanges" if not proposal["changed"] else authority.policy(proposal["planID"])
    if proposal["changed"]:
        require(decision in ("Deny","Allow","RequireApproval"), "PolicyMissing")
        if decision=="Allow" and reg.profile=="manual":
            decision="RequireApproval"
    signal=dict(resolved,uid=uid,decision=decision)
    if decision in ("Allow","RequireApproval"):
        require(now.utcoffset() == timedelta(0), "Clock")
        # Publish only the allowlisted description, never the saved plan.
        description=encode(dict(recipe=reg.recipe, action=reg.action,
                                targetRef=fingerprint(reg.target), planID=proposal["planID"]))
        digest=sha256(description).hexdigest()
        ref=store_review(uid, proposal["planID"], description)
        require(ref and ref["sha256"]==digest and ref["workflowUID"]==uid and ref["uid"], "ReviewStorage")
        signal.update(planID=proposal["planID"], reviewDigest=digest, secretUID=ref["uid"])
        if decision=="RequireApproval":
            signal["approval"]=dict(who,artifact="plan",planID=proposal["planID"],
                                    expiresAt=(now+timedelta(hours=1)).isoformat(),
                                    preview=dict(sha256=digest,workflowUID=uid,size=len(description),
                                                 mediaType="text/plain"))
    if reg.engine=="tekton":
        return {"signal":signal, "decision":decision, "plan-id":signal.get("planID","none")}
    outputs={"execution-binding":resolved,"decision":decision}
    if "approval" in signal:
        outputs["approval-request"]=signal["approval"]
    if decision in ("NoChanges","Deny"):
        outputs["execution-result"]=dict(who,outcome="Blocked" if decision=="Deny" else "NoChanges")
    return outputs


def completion(reg, request, uid, receipt):
    identity(reg, request, uid)
    require(receipt.get("workflow")==request["workflow"] and
            receipt.get("intentHash")==request["intentHash"] and
            receipt.get("outcome")=="Verified" and
            receipt.get("outputs")==dict(version="v1",workflowUID=uid,
                                         sha256=fingerprint([reg.recipe,reg.expected])), "Unknown")
    return {"result" if reg.engine=="tekton" else "execution-result": receipt}

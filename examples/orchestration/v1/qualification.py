"""Offline evidence review only. No cluster client, approval or benchmark."""
import argparse
import json
import math
import re
from pathlib import Path

from governed import require
from linux_web import assess

LOADS = ("100","500","1000","5000","retained-10000","spread-100","single-100","overflow")
METRICS = ("cpu", "memory", "pvc", "get", "list", "watch", "bytes", "throttled",
           "conflicts", "errors", "runner", "throughput", "cost")


def number(v):
    return type(v) in (int,float) and math.isfinite(v) and v >= 0


def metrics(values):
    require(all(number(values.get(k)) for k in METRICS), "Metrics")


def review_curve(rows):
    seen, groups, summary = set(), {}, []
    for r in rows:
        group = (r["engine"], r["tool"], r["placement"])
        require(group[0] in ("argo","tekton") and group[1] and group[2] in ("dense","teams"), "Scope")
        require(r["profile"] in LOADS and r["trial"] in (1,2,3), "Trial")
        key = group+(r["profile"],r["trial"])
        require(key not in seen, "Duplicate")
        seen.add(key)
        require(re.fullmatch("[a-f0-9]{64}", r["configuration"]) and
                groups.setdefault(group,r["configuration"]) == r["configuration"], "Configuration")
        require(r["withinBudget"] is True and r["duplicateRisk"] is False, "Stop")
        if r["profile"] == "overflow":
            require(r["excessAdmitted"] is False, "Overflow")
        for stage in ("idle","warmup","trialMetrics"):
            metrics(r[stage])
        result = {"scope":list(key), "cost":r["trialMetrics"]["cost"]}
        for label in ("queue","completion"):
            samples = sorted(r[label])
            require(samples and all(number(v) for v in samples), "Samples")
            result[label] = [samples[math.ceil(len(samples)*q/100)-1] for q in (50,95,99)]
        summary.append(result)
    require(groups and len(seen)==len(groups)*len(LOADS)*3, "IncompleteCurve")
    require(all((e,t,other) in groups for e,t,_ in groups for other in ("dense","teams")), "Placement")
    return summary


def recovery(row):
    timeline = [row[k] for k in ("lost","elected","resumed","safe")]
    require(all(number(v) for v in timeline) and sorted(timeline)==timeline and number(row["human"]), "Timeline")
    for key in ("reservation","workflowUID","claim"):
        require(row["before"][key] and row["before"][key]==row["after"][key], "Identity")
    require(row["writes"]==1 and row["closure"]=="Confirmed" and row["verified"] is True,"UnknownEffect")
    return {"recovery":timeline[-1]-timeline[0], "human":row["human"]}


def transition(r):
    expected = set(r["active"])
    require({"crd","controller","cli","runner"}<=expected and
            expected==set(r["components"]) and r["writers"], "Inventory")
    for version in r["components"].values():
        require(re.fullmatch("[a-f0-9]{64}",version["digest"]) and version["version"],"Pin")
    require(set(r["writers"])<=expected,"Writer")
    require(r["before"]==r["after"] and all(r["before"].get(k) for k in
            ("legacy","typed","queue","attempt","review","claim","receipt")), "Continuity")
    require(r["uncertain"] is False and r["ownershipChanged"] is False, "Hold")
    compatible=all(v["typedReader"] is True for v in r["components"].values())
    require(not (r["typedPresent"] and not compatible), "KeepCompatibleReaders")
    return "CompatibleSet" if compatible else "DisableTypedWrites"


def adoption(rows):
    keys=set()
    for r in rows:
        key=(r["person"],r["stage"])
        require(key[0] and key not in keys and key[1] in ("install","migration","second"),"Stage")
        keys.add(key)
        require(all(number(r[k]) for k in ("baseline","elapsed","edits","assists","repeats","interventions"))
                and all(r[k] is True for k in ("cleanRepeat","predict","identify","adapt","recover")), "Incomplete")
    require(len(keys)==6 and len({k[0] for k in keys})==2, "Participants")
    return "CompleteSample"


def platform(r):
    require(r["placement"] in ("kind-core","kind-integrated","eks") and r["engine"] in ("argo","tekton"),"Placement")
    require(r["ownedLab"] is True and r["cleaned"] is True and r["budgetClosed"] is True, "Lab")
    if r["placement"]=="kind-core":
        require(not r["clients"], "Standalone")
    if r["placement"]=="kind-integrated":
        require(set(r["clients"])=={"backstage","stack-mcp"}, "Integrated")
    if r["placement"]=="eks":
        require(all(r.get(k) for k in ("accountRef","targetRef","interruptions","cleanupReceipt","iamReview"))
                and number(r["cost"]), "Evidence")
    return {"transition":transition(r["upgrade"]), **recovery(r["leader"])}


def web(r):
    require(r["offering"]=="linux-web-server@v1" and r["tenant"]=="payments" and
            r["ordersDenied"] is True and r["procedure"]=={"phase":"Idle","effects":0},"Scope")
    require([s["id"] for s in r["sources"]]==["compute","agents","nginx"],"Sequence")
    for s in r["sources"]:
        require(s["mode"]=="Continuous" and s["ready"] is True and
                all(s[k] for k in ("repository","path","release")) and
                re.fullmatch("[a-f0-9]{40}",s["revision"]) and s["revision"]==s["reviewed"],"Source")
    for key in ("A","B","C"):
        receipts=r["incidents"][key]
        require(assess("linux-web/v1",receipts,r["engine"],key)=="ConsistentSample","Incident")
        require(all(row["target"]==r["inventoryRef"] for row in receipts),"Target")
        require(all(row["status"]==200 for row in receipts if row["step"]=="http-confirmed"),"HTTP")
    return "ConsistentSample"


if __name__ == "__main__":
    checks = dict(curve=review_curve, adoption=adoption, platform=platform, web=web, transition=transition)
    parser=argparse.ArgumentParser()
    parser.add_argument("review",choices=checks)
    parser.add_argument("input",type=Path)
    args=parser.parse_args()
    try:
        result=checks[args.review](json.loads(args.input.read_bytes()))
    except (KeyError, TypeError, ValueError, OSError, IndexError, AttributeError, OverflowError):
        raise SystemExit("Incomplete or inconsistent receipt")
    print(json.dumps({"proof":"offline-consistency","summary":result}))

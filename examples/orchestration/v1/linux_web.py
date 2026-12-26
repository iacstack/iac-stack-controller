"""Evaluate sanitized receipts only. No discovery or infrastructure actions."""


def assess(path, receipts, engine, incident):
    if path != "linux-web/v1" or engine not in {"argo", "tekton"} or incident not in "ABC" or len(incident) != 1:
        return "Unknown"
    if any(r.get("engine") != engine or r.get("path") != path for r in receipts):
        return "Unknown"
    if len({r.get("target") for r in receipts}) != 1 or not receipts[0].get("target"):
        return "Unknown"
    ids = [r.get("uid") for r in receipts]
    if not all(ids) or len(ids) != len(set(ids)):
        return "Unknown"
    steps = [r.get("step") for r in receipts]
    prefix = ["vm-ready", "agent-healthy", "nginx-ready", "http-confirmed"]
    paths = {
        "A": ["scheduled-detected", "still-divergent", "approved"],
        "B": ["event-detected", "rejected", "new-proposal", "approved"],
        "C": ["window-blocked", "window-open", "policy-allowed"],
    }
    expected = prefix + paths[incident] + ["claimed", "repaired", "http-confirmed"]
    if steps != expected or any(r.get("confirmed") is not True for r in receipts):
        return "Incomplete"
    if any(r.get("effect") != ("provision" if i == 0 else "repair" if s == "repaired" else "none")
           for i, (s, r) in enumerate(zip(steps, receipts))):
        return "UnexpectedEffect"
    for i in (3, -1):
        if receipts[i].get("bodyMatched") is not True:
            return "Incomplete"
    decision = receipts[-4].get("proposal")
    if not decision or any(r.get("proposal") != decision for r in receipts[-3:-1]):
        return "Unknown"
    if incident == "B" and (not receipts[5].get("proposal") or receipts[5]["proposal"] == decision
                            or receipts[6].get("proposal") != decision):
        return "Unknown"
    return "ConsistentSample"

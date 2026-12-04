"""Check migration stage ordering without publishing raw Workflow details."""
import argparse
from datetime import datetime
import json
import sys


def check_workflow(document, decision):
    status = document["status"]
    assert status["phase"] == "Succeeded", "migration workflow did not succeed"
    nodes = tuple(status["nodes"].values())

    def one(name):
        found = [node for node in nodes if node.get("displayName") == name]
        assert len(found) == 1, f"expected exactly one node named {name}"
        node = found[0]
        assert node["phase"] == "Succeeded", f"{name} did not succeed"
        return node

    def completed_before(first, second):
        end = datetime.fromisoformat(first["finishedAt"].replace("Z", "+00:00"))
        start = datetime.fromisoformat(second["startedAt"].replace("Z", "+00:00"))
        assert end <= start, "migration steps ran out of order"

    def no_work(name):
        assert all(
            n.get("phase") in ("Skipped", "Omitted") for n in nodes
            if n.get("displayName") == name
        ), f"{name} ran without approval"

    plan = one("plan")
    if decision == "no-changes":
        completed_before(plan, one("no-changes"))
        for name in ("seal-plan-bundle", "approval", "verify-plan-bundle", "authorize", "apply"):
            no_work(name)
        return
    seal, gate = one("seal-plan-bundle"), one("approval")
    completed_before(plan, seal)
    completed_before(seal, gate)
    if decision == "approve":
        verified, authorization, apply = (
            one("verify-plan-bundle"), one("authorize"), one("apply")
        )
        completed_before(gate, verified)
        completed_before(verified, authorization)
        completed_before(authorization, apply)
        no_work("approval-rejected")
    else:
        completed_before(gate, one("approval-rejected"))
        for name in ("verify-plan-bundle", "authorize", "apply"):
            no_work(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decision", choices=("approve", "reject", "no-changes"))
    args = parser.parse_args()
    try:
        check_workflow(json.load(sys.stdin), args.decision)
    except (AssertionError, KeyError, TypeError, ValueError) as exc:
        # Never print raw JSON from the workflow. Only the assertion reasons
        # above are intentionally suitable for a public CI job log.
        print(f"Adoption check failed: {exc if isinstance(exc, AssertionError) else 'invalid workflow evidence'}",
              file=sys.stderr)
        sys.exit(1)
    print(f"Adoption ordering verified ({args.decision})")

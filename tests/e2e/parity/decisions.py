"""Targeted retest for the benchmark's managed decision branches."""

import json

from benchmark import (
    LAB,
    OUT,
    EXEC,
    create,
    data,
    pending,
    done,
    review_access,
    cli,
    get,
    k,
    lab,
    pipeline,
    save,
    status,
    verify,
)


def main():
    if (
        not __debug__
        or not LAB.startswith("iacstack-rfc005-007-")
        or k("config", "current-context").stdout.strip() != "kind-" + LAB
    ):
        raise SystemExit("Expected benchmark Kind")
    assert (OUT / "operations.json").is_file()
    for engine in ("terraform", "tofu"):
        alias = "review-" + engine
        previous = OUT / ("template-" + alias + ".json")
        recorded = OUT / ("measured-" + alias + ".json")
        if not recorded.exists():
            recorded.write_bytes(previous.read_bytes())
        assert pipeline(engine, True) in lab.helm_values()["workflows"]
    names = ["compose-decision-x" + str(i) for i in range(4)]
    for n in names:
        create(n, True)
    with review_access():
        for i, n in enumerate(names):
            x = pending(n)
            assert not data(n) and not status(n).get("claim")
            assert n in cli("plan", n)
            op = "reject" if i < 2 else "approve"
            cli(op, n, "--plan-id", x["approval"]["planID"])
    validate(names)


def validate(names):
    result = []
    for i, n in enumerate(names):
        y = done(n, expect=None)
        wf = get("workflow", y["workflow"], EXEC)
        assert wf["metadata"]["uid"] == y["workflowUID"] and y["closure"] == "Confirmed"
        apps = [
            v
            for v in wf["status"]["nodes"].values()
            if v.get("templateName") == "apply" and v["type"] == "Pod"
        ]
        if i < 2:
            assert status(n)["result"]["reason"] == "ApprovalRejected"
            assert y.get("reason") == "ExecutionBlocked" and y["result"] == "ReconcileBlocked" and not apps
            assert not status(n).get("claim") and not data(n)
        else:
            assert (
                y["reason"] == "Verified"
                and len(apps) == 1
                and status(n)["claim"]["workflowUID"] == y["workflowUID"]
            )
        result.append(
            dict(
                name=n,
                uid=y["workflowUID"],
                reason=y["reason"],
                resultReason=status(n)["result"]["reason"],
                applyPods=len(apps),
            )
        )
    verify(names[2:])
    originals = json.loads((OUT / "verified-states.json").read_text())
    assert verify(list(originals)) == originals
    save("decision-retest", result)
    print("PASS", result)


if __name__ == "__main__":
    main()

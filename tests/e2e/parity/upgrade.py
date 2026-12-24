"""Argo-only quiescent compatibility. Never install old software on a shared cluster."""

import hashlib
import json
import os
import tarfile
import yaml
import benchmark as b
from lab import (
    D,
    EXEC,
    LAB,
    NS,
    TARGET,
    apply,
    cli,
    command,
    done,
    get,
    grant,
    k,
    new,
    obj,
    run,
    status,
    wait,
)


def identity(names):
    states = b.state_items(names)
    assert len({v["lineage"] for v in states.values()}) == len(names)
    return {
        n: dict(
            uid=get("iacstack", n)["metadata"]["uid"],
            sequence=run(n)["sequence"],
            flow=run(n)["workflow"],
            native=get("workflow", run(n)["workflow"], EXEC)["metadata"]["uid"],
            cm=b.lab.cm(n)["metadata"]["uid"],
            state=states[n],
        )
        for n in names
    }


def crds():
    return {
        x["metadata"]["name"]: x["metadata"]["uid"]
        for x in get("crd")["items"]
        if x["spec"]["group"] == "iacstack.io"
    }


def main():
    assert (
        __debug__
        and LAB.startswith("iacstack-rfc005-007-")
        and k("config", "current-context").stdout.strip() == "kind-" + LAB
    )
    assert not crds()
    previous = D / "previous/iacstack-controller-0.5.0.tgz"
    candidate = D / "iacstack-controller-0.6.0.tgz"
    names = ["compose-v050-x0", "compose-v050-x1"]
    account = "compat-runner"
    apply(obj("ServiceAccount", account, EXEC, "v1"))
    verbs = ["get", "list", "create", "patch", "update", "delete"]
    grant(
        TARGET,
        "compat-target",
        account,
        [
            dict(apiGroups=[""], resources=["configmaps", "secrets"], verbs=verbs),
            dict(apiGroups=["coordination.k8s.io"], resources=["leases"], verbs=verbs),
        ],
    )
    # This isolated v0.5.0 integration is the only legacy writer. The modern runners never use this SA.
    grant(
        NS,
        "compat-status",
        account,
        [
            dict(apiGroups=["iacstack.io"], resources=["iacstacks"], verbs=["get"], resourceNames=names),
            dict(
                apiGroups=["iacstack.io"],
                resources=["iacstacks/status"],
                verbs=["patch"],
                resourceNames=names,
            ),
        ],
    )
    grant(
        EXEC,
        "compat-results",
        account,
        [dict(apiGroups=["argoproj.io"], resources=["workflowtaskresults"], verbs=["create", "patch"])],
    )
    aliases = []
    for binary in ("terraform", "tofu"):
        alias = b.pipeline(binary, False)
        doc = json.loads((b.OUT / ("template-" + binary + ".json")).read_text())
        alias.pop("engine", None)
        alias["contract"] = {"authorization": True}
        alias["serviceAccountName"] = doc["spec"]["serviceAccountName"] = account
        alias["name"] = alias["templateRef"]["name"] = doc["metadata"]["name"] = "compat-" + binary
        # Avoid publishing the new output projection to the old controller.
        task = doc["spec"]["templates"][2]["container"]
        task["args"][0] = task["args"][0].replace(
            "bash /runner/scripts/apply.sh",
            """cp -R /runner/scripts /tmp/compat
sed -i 's/ --outputs-sha256 .*//g' /tmp/compat/apply.sh
bash /tmp/compat/apply.sh""",
        )
        apply(doc)
        aliases.append(alias)
    values = dict(
        defaultWorkflow=aliases[0]["name"],
        controller=dict(watchAllNamespaces=False),
        image=dict(pullPolicy="Never"),
        workflows=aliases,
    )

    def helm(chart, install=False):
        opts = (
            ["--install"]
            if install
            else [
                "--skip-crds",
                "--set",
                "image.repository=parity-controller",
                "--set-string",
                "image.tag=" + LAB,
            ]
        )
        command(
            "helm",
            "upgrade",
            "previous",
            str(chart),
            "-n",
            NS,
            *opts,
            "--wait",
            "--timeout",
            "180s",
            "-f",
            "-",
            data=yaml.safe_dump(values),
        )

    def rollout(old=False):
        k("-n", NS, "rollout", "status", "deployment/previous", "--timeout=120s")
        img = get("deployment", "previous")["spec"]["template"]["spec"]["containers"][0]["image"]
        assert img == (
            "ghcr.io/iacstack/iacstack-controller:v0.5.0" if old else "parity-controller:" + LAB
        ), img

    helm(previous, True)
    rollout(True)
    original = crds()
    assert len(original) == 4
    for i, n in enumerate(names):
        b.lab.ENGINE = ("terraform", "tofu")[i]
        new(n, "compat-", n)
    for n in names:
        wait(lambda: run(n).get("reason") == "Verified", 200)
        assert not status(n).get("capabilities")
    b.verify(names)
    before = identity(names)
    report = {
        "candidate": os.environ["CANDIDATE"],
        "original": original,
        "before": before,
        "chart": hashlib.sha256(candidate.read_bytes()).hexdigest(),
        "baselineChart": hashlib.sha256(previous.read_bytes()).hexdigest(),
    }
    b.save("upgrade", report)
    print("PASS published v0.5.0, both engines, four CRDs", flush=True)
    # Helm 3.19 show crds concatenates files without inserting YAML document separators.
    with tarfile.open(candidate, "r:gz") as archive:
        docs = [
            yaml.safe_load(archive.extractfile(member).read())
            for member in archive.getmembers()
            if member.isfile()
            and member.name.startswith("iacstack-controller/crds/")
            and member.name.endswith(".yaml")
        ]
    assert len(docs) == 7 and len({x["metadata"]["name"] for x in docs}) == 7
    assert all(x["kind"] == "CustomResourceDefinition" and x["spec"]["group"] == "iacstack.io" for x in docs)
    assert set(original) <= {x["metadata"]["name"] for x in docs}
    for name, uid in original.items():
        live = json.loads(k("get", "crd", name, "-o", "json", "--show-managed-fields").stdout)
        assert live["metadata"]["uid"] == uid
        owners = {
            entry["manager"] for entry in live["metadata"]["managedFields"] if "f:spec" in entry["fieldsV1"]
        }
        assert owners == {"helm"}, (name, owners)
    # Match the installer's Update operation. SSA conflicts with Helm 3's Update even for the same name.
    args = ["apply", "--field-manager=helm", "-f", "-"]
    k(*args, "--dry-run=server", data=yaml.safe_dump_all(docs))
    k(*args, data=yaml.safe_dump_all(docs))
    k("wait", "--for=condition=Established", "--timeout=60s", *["crd/" + x["metadata"]["name"] for x in docs])
    current = crds()
    assert len(current) == 7 and original.items() <= current.items()
    actual = {
        x["metadata"]["name"]: x["spec"] for x in get("crd")["items"] if x["spec"]["group"] == "iacstack.io"
    }
    for x in docs:
        assert actual[x["metadata"]["name"]]["versions"] == x["spec"]["versions"]
    helm(candidate)
    rollout()
    for n in names:
        wait(lambda: status(n).get("capabilities", {}).get("engine") == "argo", 100)
        assert json.loads(cli("status", n, "-o", "json"))["capabilities"]["version"] == "v1"
    assert before == identity(names)
    for n in names:
        b.lab.change(n, "after-upgrade")
    for n in names:
        assert done(n, 1)["sequence"] == 2
    after = identity(names)
    for n in names:
        old, now = before[n], after[n]
        assert now["cm"] == old["cm"] and now["uid"] == old["uid"] and now["native"] != old["native"]
        assert now["state"]["message"] == b.data(n) == "after-upgrade"
        assert (
            now["state"]["lineage"] == old["state"]["lineage"]
            and now["state"]["serial"] > old["state"]["serial"]
        )
        assert now["state"]["uid"] == old["state"]["uid"]
    assert not b.items(NS, "iacstackclaims")
    report.update(crds=current, after=after)
    b.save("upgrade", report)
    print("PASS seven CRDs, preserved identities and new verified revisions", flush=True)
    # No new gates, requests or active work. Keep all CRDs across rollback.
    command("helm", "rollback", "previous", "1", "-n", NS, "--wait", "--timeout", "180s")
    rollout(True)
    for n in names:
        wait(
            lambda: get("lease", "iacstack-controller.iacstack.io")["spec"]
            .get("holderIdentity", "")
            .startswith("previous-"),
            70,
        )
        assert run(n)["reason"] == "Verified"
    assert crds() == current and identity(names) == after
    for n in names:
        b.lab.change(n, "legacy-again")
    for n in names:
        wait(lambda: run(n).get("sequence") == 3 and run(n).get("reason") == "Verified", 180)
    final = identity(names)
    for n in names:
        assert final[n]["cm"] == before[n]["cm"] and final[n]["uid"] == before[n]["uid"]
        assert final[n]["state"]["lineage"] == before[n]["state"]["lineage"]
        assert (
            final[n]["state"]["serial"] > after[n]["state"]["serial"]
            and final[n]["state"]["message"] == b.data(n) == "legacy-again"
        )
    report.update(rollback=final)
    b.save("upgrade", report)
    command("helm", "uninstall", "previous", "-n", NS, "--wait")
    assert crds() == current and identity(names) == final
    k("-n", NS, "delete", "rolebinding", "compat-status")
    print("PASS idle legacy rollback, new revision and retention", flush=True)


if __name__ == "__main__":
    main()

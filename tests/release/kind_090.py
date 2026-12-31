# SPDX-License-Identifier: Apache-2.0
"""Exercise the verified 0.9 Linux package in disposable Kind clusters."""

import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import uuid

import kind_085 as lab

repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo / "tools/delivery"))
import check_090 as check
from check_090 import h, g, proof as p, need

base = h.ROOT
run = lab.run
V = h.VERSION
targets = ("controller", "runner-terraform", "runner-opentofu")
prev = p.PREVIOUS
prior_chart = base / "iacstack-controller-0.8.7.tgz"
PINS = {
    "controller": (
        "sha256:b22fb28f8518a228cc6c6d28127e36cfa51bd473a33bbbd7932735b22069b0fe",
        "sha256:7da7433b4451eb50dbf351118fd498dc02d982847bee8cee34422c532017ccf9",
    ),
    "runner-terraform": (
        "sha256:484c14e991c2375bc3a447891e977e01c02762a37992b2fc490147ec379d1052",
        "sha256:51f9eef9b1044b0307cb5949c5094ba5419574f256f147c474ab276b3fcabef9",
    ),
    "runner-opentofu": (
        "sha256:549688172007547ef9d50cb1e2fb9fe784278adb4923f3634de363176467e4f1",
        "sha256:f99520a0db5078bd093e9e0cd3c1835fe853156684dda93c8a96e412e4cd7a73",
    ),
}


def baseline():
    need(
        g["sha"](prior_chart) == "490ee939b3a79cf25574722a438244b0fa6c6f8c050b03f2f6e60da4aeb8f3a2",
        "Changed baseline chart",
    )
    need(
        g["sha"](base / "argo.tgz") == "df3d4983a9718ab439da50073069fc952ab355a753e74888b6c5137b2e22ebf5",
        "Changed Argo chart",
    )
    g["crd_inventory"](repo, p.BASELINE, prev, prior_chart)
    return {
        name: (config, "ghcr.io/iacstack/iacstack-" + name + "@" + digest)
        for name, (config, digest) in PINS.items()
    }


def docker_config(image):
    return run("docker", "image", "inspect", "--format", "{{.Id}}", image)


def local_images(inputs, prior):
    # Require a dedicated executor, never replace a pre-existing different tag.
    images = {}
    for version in (V, prev):
        images[version] = {}
        for target in targets:
            name = "iacstack-" + target + ":" + version
            wanted = inputs["images"][target]["config"] if version == V else prior[target][0]
            if version == prev and not run("docker", "images", "-q", name):
                run("docker", "pull", "--platform", "linux/amd64", prior[target][1])
                need(docker_config(prior[target][1]) == wanted, "Different pulled baseline")
                run("docker", "tag", prior[target][1], name)
            need(docker_config(name) == wanted, "Image not loaded from the correct package")
            images[version][target] = name
    return images


def extract_runner_cli(work, images, inputs):
    dest = work / "acceptance-cli/iacstack"
    for target in targets[1:]:
        cid = run("docker", "create", "--pull=never", "--network=none", images[V][target])
        need(re.fullmatch("[0-9a-f]{64}", cid), "Wrong container ID")
        try:
            with tempfile.TemporaryDirectory(dir=work) as raw:
                path = Path(raw) / "iacstack"
                run("docker", "cp", cid + ":/usr/local/bin/iacstack", path)
                need(g["sha"](path) == inputs["cliSHA256"], "Runner binary mismatch")
                if not dest.exists():
                    with dest.open("xb") as fd:
                        fd.write(path.read_bytes())
                    dest.chmod(0o700)
                need(g["sha"](dest) == g["sha"](path), "Changed runner binary")
        finally:
            run("docker", "rm", "--volumes", cid)
    # Exercise this same runner binary using its kubectl subcommand.
    alias = dest.with_name("kubectl-iacstack")
    if not alias.exists():
        shutil.copy2(dest, alias)
    need(g["sha"](alias) == inputs["cliSHA256"], "CLI changed")
    return alias


def observed(node, image, scope, role):
    # Resolve actual pod imageIDs in the node's runtime. Do not report requested tags as observations.
    pods = json.loads(lab.k("get", "pods", "-n", scope, "-o", "json"))["items"]
    matches = []
    for pod in pods:
        if pod["metadata"].get("deletionTimestamp"):
            continue
        for c in pod["spec"]["containers"]:
            if c["image"].removeprefix("docker.io/library/") != image:
                continue
            for s in pod.get("status", {}).get("containerStatuses", []):
                if s["name"] != c["name"] or not s.get("imageID"):
                    continue
                if role == "controller":
                    if not s.get("ready") or "running" not in s["state"]:
                        continue
                elif s["state"].get("terminated", {}).get("exitCode") != 0:
                    continue
                token = s["imageID"].split("://")[-1]
                need(re.fullmatch(r"(?:[a-z0-9._:/-]+@)?sha256:[a-f0-9]{64}", token), "Invalid observed image ID")
                raw = json.loads(run("docker", "exec", node, "crictl", "inspecti", "-o", "json", token))
                config = raw["status"]["id"]
                need(re.fullmatch("sha256:[a-f0-9]{64}", config), "Missing live config")
                matches.append(dict(podUID=pod["metadata"]["uid"], imageID=token, config=config))
    need(
        matches and len({m["config"] for m in matches}) == 1,
        "No unambiguous running or successful workload " + image,
    )
    return matches


def active(node, images, inputs, engine, upgrade=False):
    scope = lab.ARGO if engine == "argo" else "typed-tekton"
    result = {"controller": observed(node, images["controller"], lab.NS, "controller")}
    for target in targets[1:]:
        if upgrade:
            # Verify the upgraded runner itself without running an additional apply.
            pod = "probe-" + target
            command = ["bash", "-ec", "sha256sum /usr/local/bin/iacstack"]
            body = dict(
                apiVersion="v1",
                kind="Pod",
                metadata=dict(name=pod, namespace=scope),
                spec=dict(
                    restartPolicy="Never",
                    automountServiceAccountToken=False,
                    containers=[
                        dict(name="check", image=images[target], imagePullPolicy="Never", command=command)
                    ],
                ),
            )
            lab.k("create", "-f", "-", data=json.dumps(body))
            lab.k("-n", scope, "wait", "--for=jsonpath={.status.phase}=Succeeded", "pod/" + pod, "--timeout=120s")
            need(lab.k("logs", "-n", scope, pod).split()[0] == inputs["cliSHA256"], "Wrong CLI inside runner")
        result[target] = observed(node, images[target], scope, target)
    need(all(result[t][0]["config"] == inputs["images"][t]["config"] for t in targets), "Different live config")
    return result


def state(snapshot, tool):
    crds, records, lines, *_ = snapshot
    name = "web-stack" if tool == "terraform" else "hello-stack"
    uid = records[1 if tool == "terraform" else 0][0]
    parts = lines.splitlines()
    (offset,) = [i for i in (1, 3) if parts[i].endswith("/" + name + "/" + uid + "/terraform.tfstate")]
    lineage, serial = parts[offset - 1].split()
    digest = parts[offset].split()[0]
    need(lineage and serial.isdigit() and re.fullmatch("[a-f0-9]{64}", digest), "Missing persistent state")
    return dict(uid=uid, lineage=lineage, stateSHA256=digest)


def exercise(work, images, inputs, cli, mode, engine, prior):
    cases = {k: v for k, v in p.CASES.items() if v["mode"] == mode and v["engine"] == engine}
    need(
        len(cases) == 2 and not any((work / "cases" / (k + ".json")).exists() for k in cases),
        "Existing case or wrong pair",
    )
    chart = work / "bundle" / h.d.CHART
    cluster = "release-090-" + uuid.uuid4().hex[:12]
    upgraded = mode == "upgrade-rollback"
    rows = {}
    snapshots = []
    started = time.time_ns()
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        os.environ["KUBECONFIG"] = str(Path(tmp) / "config")
        need(cluster not in run("kind", "get", "clusters").split(), "Name conflict")
        try:
            run(
                "kind",
                "create",
                "cluster",
                "--name",
                cluster,
                "--image",
                "kindest/node:v1.35.0",
                "--kubeconfig",
                os.environ["KUBECONFIG"],
                "--wait",
                "3m",
            )
            need(lab.k("config", "current-context") == "kind-" + cluster, "Unexpected context")
            (node,) = run("kind", "get", "nodes", "--name", cluster).split()
            need(node == cluster + "-control-plane", "Unexpected node")
            for version in [prev, V] if upgraded else [V]:
                run("kind", "load", "docker-image", "--name", cluster, *images[version].values())
            if engine == "tekton":
                lab.tekton(base, chart, images[V], runtime=True)
            else:
                run(
                    "helm",
                    "install",
                    "argo-workflows",
                    base / "argo.tgz",
                    "-n",
                    lab.ARGO,
                    "--create-namespace",
                    "--set",
                    "controller.extraEnv[0].name=DEFAULT_REQUEUE_TIME",
                    "--set-string",
                    "controller.extraEnv[0].value=1s",
                    "--wait",
                    "--timeout",
                    "5m",
                )
                initial = prev if upgraded else V
                lab.install(
                    prior_chart if upgraded else chart, images[initial]["controller"], lab.WEB / "values.yaml"
                )
                lab.schemas(prior_chart if upgraded else chart, False)
                lab.argo_examples(cluster, cli, images[initial], upgraded, initial, runtime=True)
                if upgraded:

                    def capture():
                        phase = len(snapshots)
                        version = (prev, V, prev, V)[phase]
                        lab.ready(images[version]["controller"])
                        actual = observed(node, images[version]["controller"], lab.NS, "controller")
                        expected = (
                            prior["controller"][0] if version == prev else inputs["images"]["controller"]["config"]
                        )
                        need(actual[0]["config"] == expected, "Controller differs during migration")
                        v = lab.snapshot()
                        snapshots.append((v, actual))
                        return v

                    lab.migrate(chart, images[V], images[prev], capture=capture)
                    need(len(snapshots) == 4, "Missing upgrade, rollback or restore snapshot")
            lab.ready(images[V]["controller"])
            crds = lab.crds()
            need(sorted(crds) == inputs["crdNames"] and all(crds.values()), "Incomplete live CRDs")
            configs = active(node, images[V], inputs, engine, upgraded)
            for name, spec in cases.items():
                tool = spec["tool"]
                runner = "runner-terraform" if tool == "terraform" else "runner-opentofu"
                app = {key: configs[key] for key in ("controller", runner)}
                row = dict(
                    spec,
                    id=name,
                    inputsSHA256=g["sha"](work / "acceptance-inputs.json"),
                    manifestSHA256=g["sha"](work / "bundle/manifest.json"),
                    digests=g["read"](work / "bundle/manifest.json")["digests"],
                    chartSHA256=g["sha"](chart),
                    cliSHA256=g["sha"](cli),
                    crds=len(crds),
                    crdUIDs=crds,
                    observedConfigs={k: x[0]["config"] for k, x in app.items()},
                    runtime=app,
                    ready=True,
                    assertionsComplete=True,
                    startedNs=started,
                )
                if upgraded:
                    first, current, rolled, last = [s[0] for s in snapshots]
                    need(
                        sorted(first[0]) == inputs["previousCRDNames"]
                        and current[0] == rolled[0] == last[0] == crds,
                        "CRDs changed during migration",
                    )
                    history = [state(s[0], tool) for s in snapshots]
                    need(all(x == history[0] for x in history), "Identity or state drift")
                    row.update(
                        previousVersion=prev,
                        previousSHA=g["git"](repo, "rev-parse", "refs/tags/v0.8.7^{commit}"),
                        previousChartSHA256=g["sha"](prior_chart),
                        previousCRDs=len(first[0]),
                        previousCRDUIDs=first[0],
                        rolledBackCRDUIDs=rolled[0],
                        restoredCRDUIDs=last[0],
                        before=history[0],
                        upgraded=history[1],
                        rolledBack=history[2],
                        restored=history[3],
                        controllers=[s[1] for s in snapshots],
                        identityPreserved=True,
                        rollbackReady=True,
                        rollbackComplete=True,
                    )
                rows[name] = row
        finally:
            run("kind", "delete", "cluster", "--name", cluster, "--kubeconfig", os.environ["KUBECONFIG"])
            need(
                cluster not in run("kind", "get", "clusters").split()
                and not run("docker", "ps", "-aq", "--filter", "label=io.x-k8s.kind.cluster=" + cluster),
                "Cleanup failed",
            )
    need(rows.keys() == cases.keys(), "Missing observations")
    for key, row in rows.items():
        g["write"](
            work / "cases" / (key + ".json"),
            dict(row, status="PASS", cleanupComplete=True, exitCode=0, completedNs=time.time_ns()),
        )


def main():
    os.umask(0o077)
    need(
        not any(os.getenv(key) for key in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")),
        "Unexpected credentials",
    )
    work = h.d.BASE
    packet = g["read"](base / h.PACKET)
    need(
        packet["phase"] == "linux"
        and packet["source"] == dict(g["source_id"](repo), version=V)
        and packet["producer"] == os.environ["GITHUB_RUN_ID"]
        and p.digest(packet) == os.environ["REVIEW_SHA"],
        "Wrong review packet",
    )
    g["check_frozen_index"](work, packet["index"])
    inputs = p.inputs(packet)
    prior = baseline()
    g["write"](work / "acceptance-inputs.json", inputs)
    for name in ("cases", "acceptance-cli", "security"):
        (work / name).mkdir(mode=0o700)
    check.scan(packet, base / "trivy.tar.gz")
    images = local_images(inputs, prior)
    cli = extract_runner_cli(work, images, inputs)
    for mode, engine in (("install", "argo"), ("install", "tekton"), ("upgrade-rollback", "argo")):
        exercise(work, images, inputs, cli, mode, engine, prior)
    check.verify(packet)


if __name__ == "__main__":
    main()

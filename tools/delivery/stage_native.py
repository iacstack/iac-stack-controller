# SPDX-License-Identifier: Apache-2.0
"""Private native staging on an ephemeral public GitHub worker."""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import sys
import zipfile

import custody as k
import native_client
import reproducible

ROOT, g, need = k.ROOT, k.gate, k.need
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests/release"))


def upstream(local, identity, arch):
    collect = runpy.run_path(str(ROOT / "scripts/collect-native-runner-sources.py"))
    verify = runpy.run_path(str(ROOT / "scripts/verify-upstream-source-artifacts.py"))
    index = collect["delivery_index"](ROOT / "licensing/native")
    raw = collect["serialized"](index)
    modules = k.read(ROOT / "licensing/go-modules.json")["modules"]
    engines = k.read(ROOT / "licensing/native/observed-images.json")["engines"]
    notices = dict(goModules=len(modules), moduleLegalFiles=sum(len(m["legalFiles"]) for m in modules),
                   goRuntimeLegalFiles=len(index["goRuntimeNotices"]))
    producer = g["native_identity"](local, {name: identity[name] for name in k.SOURCE},
                                    identity["scopeSHA256"], identity["version"])
    producer.update(platform="linux/" + arch, controlPlaneSHA=identity["controlPlaneSHA"])
    g["write"](local / "producer.json", producer)
    cli, images = set(), {}
    for name in k.IMAGES:
        config, _ = k.oci["inspect"](local / name, arch, version=identity["version"], revision=identity["candidateSHA"])
        count = verify["check_inventory"](local, name, arch, producer, config, dict(source_sha=identity["candidateSHA"]),
                                          notices, index, cli, engines, ROOT)
        images[arch + "/" + name] = dict(config=config, inventorySHA256=producer["inventories"][name],
                                        nativeIndex=producer["indexes"][name], installedPackages=count)
    need(len(cli) == 1 and k.checksum(next(iter(cli))), "Runner CLIs differ")
    result = dict(images=images, runnerCLI=next(iter(cli)))
    if arch == "amd64":
        src = k.source["check"](local, local / "source-manifest.json")
        payload = dict(indexSHA256=k.digest(raw), files=len(index["files"]), bytes=sum(r["bytes"] for r in index["files"]))
        need(verify["check_payload"](local / src["source_archive"], raw, index) == payload, "Source payload drift")
        chart = local / ("iacstack-controller-" + identity["version"][1:] + ".tgz")
        verify["check_chart"](local, dict(src, chart_archive_sha256=g["sha"](chart)), ROOT)
        result.update(payload=payload, archive=src["source_archive"])
    g["write"](local / "upstream.json", result)
    return result


def build(local, identity, arch):
    from quickstarts_080 import check
    version = identity["version"]
    work = local.parent / "work"
    work.mkdir(mode=0o700)
    env = dict(os.environ, VERSION=version, ARCH=arch, RUNNER_TEMP=str(work), GITHUB_SHA=identity["candidateSHA"])
    need(not any(env.get(x) for x in ("GITHUB_TOKEN", "GH_TOKEN", "DOCKER_AUTH_CONFIG")), "No build credentials")
    os.environ.update(ARCH=arch)
    need(g["cpu"]() == arch, "Native Linux host required")
    cases = {}
    reports = local / "reports"
    reports.mkdir(mode=0o700)

    def proof(labels, data):
        digest = k.digest(data)
        (reports / digest).write_bytes(data)
        for label in labels:
            need(label not in cases, "Duplicate acceptance case")
            cases[label] = dict(reportSHA256=digest, status="PASS", cleanupComplete=True)

    def run(*args):
        return subprocess.check_output(args, cwd=ROOT, env=env, stderr=subprocess.STDOUT)

    proof(["cli/linux/" + arch], (local / "cli.json").read_bytes())
    plugin = next((local / "kubectl-plugin").glob("*.zip"))
    binary = work / "kubectl-iacstack"
    with zipfile.ZipFile(plugin) as archive:
        binary.write_bytes(archive.read(binary.name))
    binary.chmod(0o700)
    run("helm", "lint", "charts/iacstack-controller", "--strict")
    run("helm", "package", "charts/iacstack-controller", "--version", version[1:], "--app-version", version,
        "--destination", work)
    chart = local / ("iacstack-controller-" + version[1:] + ".tgz")
    reproducible.chart(work / chart.name, chart)
    shutil.copyfile(chart, work / chart.name)
    run("bash", ".github/ci/check-native-chart.sh", chart, version)
    check(binary, chart, version)
    smoke = run("bash", ".github/ci/native-086.sh")
    proof(["native/" + arch + "/" + target for target in k.IMAGES], smoke)
    for name in k.IMAGES:
        for suffix in ("", "-inventory.json"):
            (work / (name + suffix)).rename(local / (name + suffix))
    run("trivy", "image", "--image-src", "docker", "--scanners", "vuln", "--timeout", "10m",
        "--format", "json", "--output", local / "scan.json", "iacstack-controller:" + version)
    run("bash", ".github/ci/hosted-prereqs.sh", "fixtures")
    for driver in ("argo", "tekton", "upgrade") if arch == "amd64" else ("argo", "tekton"):
        # The versioned harness checks both tools, live identities and teardown.
        data = run(sys.executable, "-B", "-c",
                   "import sys; sys.path.insert(0,'tests/release'); from kind_085 import exercise; "
                   "from pathlib import Path; exercise(Path(sys.argv[1]), sys.argv[2], version_tag=sys.argv[3], runtime=True)",
                   work, driver, version)
        need(("PASS cleanup " + driver).encode() in data, "Missing Kind cleanup")
        labels = []
        for tool in ("terraform", "tofu"):
            if driver == "upgrade":
                labels.append("upgrade-rollback/argo/" + tool)
            else:
                labels.append(f"quickstart/{arch}/{driver}/{tool}")
                if arch == "amd64":
                    labels.append(f"install/{driver}/{tool}")
        proof(labels, data)
    g["write"](local / "acceptance.json", dict(identity=identity, cases=cases))
    if arch == "amd64":
        run("bash", ".github/ci/hosted-prereqs.sh", "chart", chart, local)
        run("bash", "scripts/package-corresponding-source.sh", local, version)
        archive, = local.glob("*_source.tar.gz")
        k.source["create"](local, archive.name, identity["candidateSHA"], identity["candidateTree"], version)
    return upstream(local, identity, arch)

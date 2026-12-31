# SPDX-License-Identifier: Apache-2.0
"""Build a native pair and publish only that pair from one protected dispatch."""
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import urllib.request

import custody as k
import native_client

g, root, need = k.gate, k.ROOT, k.need
cli = g["plugin"]
release = runpy.run_path(str(root / ".github/ci/reviewed-release.py"))
PHASES = ("linux", "windows", "darwin")
RUNNERS = {"linux": ("ubuntu-24.04", "ubuntu-24.04-arm"),
           "windows": ("windows-2025", "windows-11-arm"),
           "darwin": ("macos-15-intel", "macos-15")}
PATH = ".github/workflows/hosted-distribution.yml"
BASE = Path(os.environ.get("RUNNER_TEMP", ".")).resolve() / "distribution"
VERSION = os.environ.get("VERSION", "")
PHASE = os.environ.get("DELIVERY_PHASE", "")
CHART = "iacstack-controller-" + VERSION[1:] + ".tgz"


def version_tuple(tag):
    need(re.fullmatch(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", tag), "Expected stable version")
    return tuple(map(int, tag[1:].split(".")))


def context(action):
    env = os.environ
    need(PHASE in PHASES and version_tuple(VERSION) >= (0, 8, 7), "Unsupported distribution")
    need(VERSION != "v0.9.0", "v0.9.0 requires the private review and explicit promotion phases")
    jobs = {"select": "select", "build": "native", "publish": "publish" if PHASE == "linux" else "append"}
    need(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_JOB"] == jobs[action]
         and env["GITHUB_REPOSITORY"] == g["REPO"] and env["GITHUB_REF"] == "refs/heads/main"
         and env["GITHUB_REF_PROTECTED"] == "true" and env["GITHUB_RUN_ATTEMPT"] == "1"
         and env["GITHUB_WORKFLOW_REF"] == g["REPO"] + "/" + PATH + "@refs/heads/main",
         "Protected first attempt required")
    identity = g["source_id"](root)
    need(identity["candidateSHA"] == env["REVISION"] == env["GITHUB_SHA"] == env["GITHUB_WORKFLOW_SHA"],
         "Dispatch must name the checked-out main revision")
    return dict(identity, version=VERSION)


def deployment_guard():
    # Refuse implicit creation of an unrestricted deployment environment.
    path = "environments/controller-release"
    env = g["gh"](path)
    need(env["name"] == "controller-release" and env["deployment_branch_policy"] ==
         dict(protected_branches=False, custom_branch_policies=True), "Missing deployment restrictions")
    policies = g["gh"](path + "/deployment-branch-policies")
    rule, = policies["branch_policies"]
    need(policies["total_count"] == 1 and rule["name"] == "main" and rule["type"] == "branch"
         and g["gh"]("branches/main")["protected"] is True, "Expected protected main only")


def targets(phase):
    return [phase + "/" + arch for arch in k.CPUS]


def metadata_names(phase):
    if phase == "linux":
        return cli["KREW"], cli["CHECKSUMS"]
    return f"iacstack-{phase}.yaml", f"kubectl-iacstack-{phase}-SHA256SUMS"


def asset_names(version, phase):
    return {cli["filename"](version, t) for t in targets(phase)} | set(metadata_names(phase))


def current(identity, previous=None):
    item = g["gh"]("releases/latest")
    need(not item["draft"] and not item["prerelease"], "No stable base")
    if PHASE == "linux" and previous is None:
        need(version_tuple(item["tag_name"]) < version_tuple(VERSION), "Latest already reached this version")
        need(not g["git"](root, "ls-remote", "--tags", "https://github.com/" + g["REPO"], "refs/tags/" + VERSION)
             and not any(r["tag_name"] == VERSION for r in g["gh"]("releases?per_page=100")),
             "Existing tag or release requires inspection")
    else:
        need(item["tag_name"] == VERSION and not item["immutable"]
             and g["gh"]("commits/" + VERSION)["sha"] == identity["candidateSHA"],
             "Wrong release version, revision or immutability")
        if previous is None:
            names = set().union(*(asset_names(VERSION, p) for p in PHASES[:PHASES.index(PHASE)]))
            previous = {a["name"]: k.checksum(a["digest"], "sha256:")[7:] for a in item["assets"]}
            # k.checksum validates the entire prefixed digest.
            need(set(previous) == names, "Unexpected or incomplete prior assets")
        release["verify_assets"](item["assets"], previous)
    return item


def select(identity):
    deployment_guard()
    need(g["gh"]("branches/main")["commit"]["sha"] == identity["candidateSHA"], "Main moved")
    if VERSION == "v0.8.7":
        # The two native builds accepted on 52681779536 used this product.
        # Only release tooling, workflow documentation and its tests may differ.
        base = "b44feb69ac63bd006f3c9f2c96e416c279e0201f"
        g["git"](root, "merge-base", "--is-ancestor", base, "HEAD")
        delta = g["git"](root, "diff", "--name-only", "--no-renames", base, "HEAD").splitlines()
        need(set(delta) <= set((root / "tools/delivery/087-delivery-paths.txt").read_text().splitlines()),
             "Product changed since qualification")
    item = current(identity)
    matrix = [dict(runner=runner, target=t, key=t.replace("/", "-"), cpu=t.split("/")[1])
              for runner, t in zip(RUNNERS[PHASE], targets(PHASE))]
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("matrix=" + json.dumps(dict(include=matrix)), file=out)
        print("base=" + str(item["id"]), file=out)


def build(identity):
    target = os.environ["TARGET"]
    need(target in targets(PHASE) and target == native_client.host() and
         not any(os.environ.get(x) for x in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")),
         "Wrong build host or credentials")
    BASE.mkdir()
    scope = dict(identity, cliPlatforms=[target])
    cli["package"](root, BASE, scope, os.environ.copy(), collector=native_client.notices)
    name = cli["filename"](VERSION, target)
    (BASE / "kubectl-plugin" / name).rename(BASE / name)
    if PHASE == "linux":
        arch = target.split("/")[1]
        subprocess.run(["docker", "buildx", "create", "--use"], check=True)
        for image in k.IMAGES:
            subprocess.run(["docker", "buildx", "build", "--pull", "--platform", target, "--target", image,
                            "--tag", f"ghcr.io/iacstack/iacstack-{image}:{VERSION}",
                            "--label", "org.opencontainers.image.revision=" + identity["candidateSHA"],
                            "--label", "org.opencontainers.image.source=https://github.com/" + g["REPO"],
                            "--label", "org.opencontainers.image.version=" + VERSION,
                            "--provenance=mode=min", "--sbom=true", "--output",
                            f"type=oci,dest={BASE / image},tar=false", "."], check=True)
        if arch == "amd64":
            subprocess.run(["helm", "package", "charts/iacstack-controller", "--version", VERSION[1:],
                            "--app-version", VERSION, "--destination", BASE], check=True)
            subprocess.run(["bash", ".github/ci/check-native-chart.sh", BASE / CHART, VERSION], check=True)
            subprocess.run(["bash", "scripts/package-corresponding-source.sh", BASE, VERSION], check=True)
    # Only finished distributables are uploaded. The single-CPU Krew files are temporary.
    output = BASE.parent / "packages"
    output.mkdir()
    names = [name]
    if PHASE == "linux":
        names.extend(k.IMAGES)
        if target == "linux/amd64":
            archive, = BASE.glob("*_source.tar.gz")
            names.extend([CHART, archive.name])
    for member in names:
        (BASE / member).rename(output / member)


def clients(identity, folder):
    folder.mkdir()
    hashes = {}
    for target in targets(PHASE):
        name = cli["filename"](VERSION, target)
        archive = BASE / target.split("/")[1] / name
        cli["verify_archive"](archive, identity, target, os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"])
        archive.rename(folder / name)
        hashes[name] = g["sha"](folder / name)
    manifest, checksums = metadata_names(PHASE)
    (folder / manifest).write_bytes(cli["manifest_bytes"](dict(identity, cliPlatforms=targets(PHASE)), hashes))
    hashes[manifest] = g["sha"](folder / manifest)
    (folder / checksums).write_bytes(cli["checksum_list"](hashes))
    hashes[checksums] = g["sha"](folder / checksums)
    return hashes


def assemble_registry(identity, *, frozen_chart=False):
    bundle = BASE / "bundle"
    bundle.mkdir()
    (BASE / "amd64" / CHART).rename(bundle / CHART)
    subprocess.run(["bash", ".github/ci/check-native-chart.sh", bundle / CHART, VERSION], check=True)
    if frozen_chart:
        (BASE / "amd64/chart").rename(bundle / "chart")
        for cpu in k.CPUS:
            folder = bundle / "native" / cpu
            folder.mkdir(parents=True)
            (BASE / cpu / "producer.json").rename(folder / "producer.json")
            for image in k.IMAGES:
                name = image + "-inventory.json"
                (BASE / cpu / name).rename(folder / name)
                row = k.read(folder / name)
                config, _ = k.oci["inspect"](BASE / cpu / image, cpu, revision=identity["candidateSHA"], version=VERSION)
                need(row["target"] == image and row["config"] == config and row["platform"] == "linux/" + cpu
                     and row["revision"] == identity["candidateSHA"], "Image inventory differs")
    else:
        subprocess.run(["bash", ".github/ci/hosted-prereqs.sh", "chart", bundle / CHART, bundle], check=True)
    k.oci["assemble"](BASE, bundle, revision=identity["candidateSHA"] if frozen_chart else None)
    archive, = (BASE / "amd64").glob("*_source.tar.gz")
    archive.rename(bundle / archive.name)
    ref = identity["candidateSHA"]
    data = k.source["create"](bundle, archive.name, ref, identity["candidateTree"], VERSION)
    digests = {}
    for name in (*k.IMAGES, "chart"):
        desc, = k.read(bundle / name / "index.json")["manifests"]
        digests[name] = k.checksum(desc["digest"], "sha256:")
    chart_hash = g["sha"](bundle / CHART)
    chart = k.read(bundle / "chart/blobs/sha256" / digests["chart"][7:])
    need(any(layer["digest"] == "sha256:" + chart_hash for layer in chart["layers"]), "Wrong chart layer")
    data.update(digests=digests, chart_archive_sha256=chart_hash)
    if frozen_chart:
        data["control_plane_sha"] = ref
    g["write"](bundle / "manifest.json", data)
    if frozen_chart:
        import evidence_090
        evidence_090.applicability(bundle, data)
    g["write"](BASE / "bundle-index.json", dict(schema=1, files=g["inventory"](bundle)))
    if frozen_chart:
        runpy.run_path(str(root / ".github/ci/release-cycle.py"))["verify_image_attestations"](bundle, digests)
    return data


def registry(identity):
    publish_registry(identity, assemble_registry(identity))


def publish_registry(identity, data):
    ref, chart_hash = identity["candidateSHA"], data["chart_archive_sha256"]
    bundle = BASE / "bundle"
    args = SimpleNamespace(private=BASE, candidate=root, version=VERSION)
    g["transfer_verified"](args, ref, g["sha"](bundle / "manifest.json"), g["sha"](BASE / "bundle-index.json"))
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, DOCKER_CONFIG=tmp)
        subprocess.run(["helm", "pull", "oci://ghcr.io/iacstack/charts/iacstack-controller",
                        "--version", VERSION[1:], "--destination", tmp], check=True, env=env)
        need(g["sha"](Path(tmp) / CHART) == chart_hash, "Published chart differs")
    print("Published", json.dumps(data, sort_keys=True), flush=True)


def publish(identity):
    deployment_guard()
    folder = BASE / "assets"
    hashes = clients(identity, folder)
    item = current(identity)
    need(str(item["id"]) == os.environ["BASE_RELEASE"], "Latest changed during build")
    ref = identity["candidateSHA"]
    if PHASE == "linux":
        registry(identity)
        ticket = release["create_draft"](VERSION, k.digest(k.encode(hashes)), identity, ref, hashes)
        release["upload_plugins"](ticket, folder, hashes)
        need(g["gh"]("releases/latest")["id"] == item["id"], "Latest changed")
        notes = (f"IaC Stack Controller {VERSION}\n\nSource revision `{ref}`. "
                 "Linux AMD64 and ARM64, Helm chart and multi-platform controller and runner images. "
                 "Windows and macOS packages are added independently when available. "
                 "Use the checksum list for your platform.\n\n"
                 f"[Build](https://github.com/{g['REPO']}/actions/runs/{os.environ['GITHUB_RUN_ID']})")
        item = release["api"]("releases/" + str(ticket["draftID"]), "PATCH",
                              dict(draft=False, prerelease=False, make_latest="true", body=notes))
        expected = hashes
    else:
        expected = {a["name"]: a["digest"][7:] for a in item["assets"]}
        for name, digest in hashes.items():
            need(current(identity, expected)["id"] == item["id"] and name not in expected, "Asset conflict")
            url = f"https://uploads.github.com/repos/{g['REPO']}/releases/{item['id']}/assets?name={name}"
            uploaded = json.loads(subprocess.check_output(["gh", "api", url, "--method", "POST", "--header",
                                  "Content-Type: application/octet-stream", "--input", str(folder / name)]))
            release["verify_assets"]([uploaded], {name: digest})
            expected[name] = digest
    need(current(identity, expected)["id"] == item["id"], "Unexpected Latest")
    for name, digest in hashes.items():
        url = f"https://github.com/{g['REPO']}/releases/download/{VERSION}/{name}"
        with urllib.request.urlopen(url, timeout=120) as response:
            need(k.digest(response.read()) == digest, "Anonymous download differs")
    print("Verified Latest", item["html_url"], PHASE, hashes)


if __name__ == "__main__":
    action = sys.argv[1]
    {"select": select, "build": build, "publish": publish}[action](context(action))

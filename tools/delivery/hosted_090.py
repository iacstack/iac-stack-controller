# SPDX-License-Identifier: Apache-2.0
"""Controller 0.9 only. One native producer per target, one reviewed promotion."""
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import zipfile

import distribution as d
import evidence_090 as proof

g, k, cli, need = d.g, d.k, d.cli, d.need
api = d.release["api"]
VERSION = "v0.9.0"
TARGETS = {t.replace("/", "_"): t for p in d.PHASES for t in d.targets(p)}
MAX = 2**31 - 1
PACKET = "review.json"
ROOT = d.BASE.parent
REPO = g["REPO"]
PREFIX = "review-controller-090-"
REVIEWER = "DavidFerreira21"  # MAINTAINERS.md
JOBS = {"start": "open090", "build": "pack090", "upload": "pack090",
        "review": "review090", "promote": "promote090"}


def context(action, env):
    publish = action == "promote"
    need(env["VERSION"] == d.VERSION == VERSION and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
         and env["GITHUB_JOB"] == JOBS[action] and env["GITHUB_REPOSITORY"] == REPO
         and env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == REVIEWER
         and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_REF_PROTECTED"] == "true"
         and env["GITHUB_WORKFLOW_REF"] == REPO + "/" + d.PATH + "@refs/heads/main"
         and env["RUNNER_ENVIRONMENT"] == "github-hosted" and env["GITHUB_RUN_ATTEMPT"] == "1"
         and env["REVISION"] == env["GITHUB_SHA"] == env["GITHUB_WORKFLOW_SHA"]
         and env["REQUEST"] == ("publish-090" if publish else "prepare-090"),
         "Expected the first protected maintainer dispatch")
    source = g["source_id"](d.root)
    need(source["candidateSHA"] == env["REVISION"], "Checkout differs from dispatch")
    producer = env["PRODUCER_RUN"] if publish else env["GITHUB_RUN_ID"]
    need(re.fullmatch(r"[1-9][0-9]{0,18}", producer) and
         ((publish and producer != env["GITHUB_RUN_ID"] and g["HASH"].fullmatch(env["APPROVED_PACKET"])
           and g["HASH"].fullmatch(env.get("APPROVED_EVIDENCE", "")))
          or (not publish and not env["PRODUCER_RUN"] and not env["APPROVED_PACKET"]
              and not env.get("APPROVED_EVIDENCE"))),
         "Approval requires a distinct producer and both review hashes")
    return dict(source, version=VERSION), producer


def preflight(identity, producer):
    d.deployment_guard()
    ref = identity["candidateSHA"]
    need(g["gh"]("branches/main")["commit"]["sha"] == ref, "Protected main moved")
    need(not g["git"](d.root, "ls-remote", "--tags", "https://github.com/" + REPO,
                       "refs/tags/" + VERSION, "refs/tags/" + PREFIX + producer), "Tag collision")
    latest = g["gh"]("releases/latest")
    need(latest["tag_name"] == "v0.8.7" and not latest["draft"] and not latest["prerelease"],
         "Unexpected stable baseline")
    rows = json.loads(subprocess.check_output(["gh", "api", "--paginate", "--slurp",
                                             "repos/" + REPO + "/releases?per_page=100"],
                                             stderr=subprocess.DEVNULL))
    releases = [r for page in rows for r in page]
    need(not any(r["tag_name"] == VERSION for r in releases), "Inspect existing v0.9.0 release")
    return [r for r in releases if r["tag_name"].startswith(PREFIX)]


def check_draft(item, identity, producer):
    need(item["draft"] is True and item["author"]["login"] == "github-actions[bot]"
         and item["target_commitish"] == identity["candidateSHA"] and item["tag_name"] == PREFIX + producer
         and item["body"] == "Transport only. Never publish. Run " + producer,
         "Review draft changed")
    g["run_id"](item["id"])
    return item


def matrix():
    return {"include": [
        dict(target=f"{system}/{cpu}", cpu=cpu, runner=runner)
        for system in d.PHASES for cpu, runner in zip(k.CPUS, d.RUNNERS[system], strict=True)
    ]}


def open_review(identity, producer):
    need(not preflight(identity, producer), "Inspect existing review draft")
    item = api("releases", "POST", dict(tag_name=PREFIX + producer, target_commitish=identity["candidateSHA"],
               name="DO NOT PUBLISH - native review " + producer, draft=True,
               body="Transport only. Never publish. Run " + producer))
    check_draft(item, identity, producer)
    fresh, = preflight(identity, producer)
    need(fresh["id"] == item["id"] and not fresh["assets"], "Unexpected draft or assets")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        print("matrix=" + json.dumps(matrix(), separators=(",", ":")), file=f)


def bundle_name(key):
    return "native-" + key.replace("_", "-") + ".zip"


def allowed(name, target, identity):
    if name in ("cli.json", cli["filename"](VERSION, target)):
        return True
    if not target.startswith("linux/"):
        return False
    top, _, rest = name.partition("/")
    if top in k.IMAGES or (target == "linux/amd64" and top == "chart"):
        return bool(re.fullmatch(r"index\.json|oci-layout|blobs/sha256/[0-9a-f]{64}", rest))
    if name == "producer.json" or name in {x + "-inventory.json" for x in k.IMAGES}:
        return True
    return target == "linux/amd64" and name in {
        d.CHART, "iac-stack-controller_" + identity["candidateSHA"] + "_source.tar.gz"}


def target_key():
    key = os.environ["TARGET"].replace("/", "_")
    need(TARGETS.get(key) == d.native_client.host() == os.environ["TARGET"], "Unexpected host")
    return key


def build(identity):
    need(not any(os.getenv(name) for name in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")),
         "Build cannot consume transport credentials")
    key = target_key()
    target = TARGETS[key]
    stage = ROOT / "native-output" / target.split("/")[1]
    stage.mkdir(parents=True)
    local = ROOT / "client"
    result = d.native_client.build(local, identity, target)
    plugin = cli["filename"](VERSION, target)
    (local / "kubectl-plugin" / plugin).rename(stage / plugin)
    report = g["read"](local / "cli.json")
    need(result == report, "Native client receipt changed")
    g["write"](stage / "cli.json", proof.client(report, identity, target,
                                               os.environ["GITHUB_RUN_ID"], g["sha"](stage / plugin)))
    if target.startswith("linux/"):
        need(target == "linux/" + os.environ["ARCH"], "Unexpected Linux CPU")
        subprocess.run(["bash", ".github/ci/native-086.sh", "build"], check=True)
        for image in k.IMAGES:
            for name in (image, image + "-inventory.json"):
                (ROOT / name).rename(stage / name)
        producer = g["native_identity"](stage, identity, proof.scope_digest(identity), VERSION)
        g["write"](stage / "producer.json", producer)
    if target == "linux/amd64":
        subprocess.run(["helm", "package", "charts/iacstack-controller", "--version", VERSION[1:],
                        "--app-version", VERSION, "--destination", stage], check=True)
        subprocess.run(["bash", ".github/ci/check-native-chart.sh", stage / d.CHART, VERSION], check=True)
        subprocess.run(["bash", ".github/ci/hosted-prereqs.sh", "chart", stage / d.CHART, stage], check=True)
        subprocess.run(["bash", "scripts/package-corresponding-source.sh", stage, VERSION], check=True)
    archive = ROOT / bundle_name(key)
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        for path in sorted(stage.rglob("*")):
            need(not path.is_symlink(), "No links allowed")
            if path.is_dir():
                continue
            name = path.relative_to(stage).as_posix()
            need(allowed(name, target, identity) and path.is_file() and path.stat().st_nlink == 1,
                 "Unexpected native output")
            z.write(path, name)
    need(0 < archive.stat().st_size <= MAX, "Release asset limit exceeded")


def upload(draft, path):
    size = path.stat().st_size
    need(0 < size <= MAX and not any(a["name"] == path.name for a in draft["assets"]), "Asset conflict")
    digest = g["sha"](path)
    url = "https://uploads.github.com/repos/" + REPO + "/releases/" + g["run_id"](draft["id"])
    asset = json.loads(subprocess.check_output([
        "gh", "api", url + "/assets?name=" + path.name, "--method", "POST", "--header",
        "Content-Type: application/octet-stream", "--input", str(path)], stderr=subprocess.DEVNULL, timeout=900))
    d.release["verify_assets"]([asset], {path.name: digest})
    need(asset["size"] == size, "Draft size mismatch")
    return digest


def download(asset, path, expected):
    k.checksum(expected)
    d.release["verify_assets"]([asset], {path.name: expected})
    need(0 < asset["size"] <= (1024**2 if path.name in (PACKET, proof.FILE) else MAX), "Invalid draft size")
    url = "repos/" + REPO + "/releases/assets/" + g["run_id"](asset["id"])
    with path.open("xb") as out:
        subprocess.run(["gh", "api", url, "-H", "Accept: application/octet-stream"],
                       stdout=out, stderr=subprocess.DEVNULL, timeout=900, check=True)
    need(path.stat().st_size == asset["size"] and g["sha"](path) == expected, "Draft readback mismatch")


def unpack(path, folder, target, identity):
    folder.mkdir(parents=True)
    with zipfile.ZipFile(path) as z:
        left = MAX
        for member in z.infolist():
            name = member.filename
            parts = PurePosixPath(name)
            left -= member.file_size
            need(name == parts.as_posix() == member.orig_filename and not parts.is_absolute()
                 and ".." not in parts.parts and "\\" not in name and ":" not in name
                 and stat.S_IFMT(member.external_attr >> 16) in (0, stat.S_IFREG)
                 and member.compress_type == zipfile.ZIP_STORED and left >= 0 and allowed(name, target, identity),
                 "Unsafe native archive")
            p = folder / name
            p.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as src, p.open("xb") as dst:
                shutil.copyfileobj(src, dst)


def collect(identity, run, draft, expected, publish):
    rows = {a["name"]: a for a in draft["assets"]}
    names = {bundle_name(key) for key in TARGETS}
    if publish:
        names.update((PACKET, proof.FILE))
    need(len(rows) == len(draft["assets"]) and set(rows) == names, "Incomplete or extra outputs")
    if publish:
        receipt = ROOT / PACKET
        download(rows[PACKET], receipt, expected)
        packet = g["read"](receipt)
        need(packet["source"] == identity and packet["producer"] == run and packet["draft"] == draft["id"],
             "Wrong review scope")
        expected = packet["inputs"]
    need(set(expected) == set(TARGETS), "Missing native job receipt")
    for key, target in TARGETS.items():
        archive = ROOT / bundle_name(key)
        download(rows[archive.name], archive, expected[key])
        unpack(archive, d.BASE / key, target, identity)
        archive.unlink()
    ids = {bundle_name(key): rows[bundle_name(key)]["id"] for key in TARGETS}
    result = assemble(identity, run, expected, draft["id"], ids)
    if publish:
        need(result == packet and k.digest(k.encode(result)) == os.environ["APPROVED_PACKET"],
             "Review no longer matches the reconstructed release")
        evidence = ROOT / proof.FILE
        download(rows[proof.FILE], evidence, os.environ["APPROVED_EVIDENCE"])
        summary = g["read"](evidence)
        need(proof.digest(summary) == os.environ["APPROVED_EVIDENCE"], "Noncanonical package evidence")
        proof.validate(summary, result)
    return result


def assemble(identity, run, expected, draft_id, ids):
    folder = d.BASE / "assets"
    folder.mkdir()
    hashes, receipts = {}, {}
    for phase in d.PHASES:
        files = {}
        for target in d.targets(phase):
            name = cli["filename"](VERSION, target)
            src = d.BASE / target.replace("/", "_") / name
            cli["verify_archive"](src, identity, target, run, "1")
            receipt = src.parent / "cli.json"
            files[name] = g["sha"](src)
            report = proof.client(g["read"](receipt), identity, target, run, files[name], sealed=True)
            need(g["sha"](receipt) == proof.digest(report), "Noncanonical CLI installation receipt")
            receipts[target] = dict(report=report, sha256=proof.digest(report))
            src.rename(folder / name)
        meta, sums = d.metadata_names(phase)
        (folder / meta).write_bytes(cli["manifest_bytes"](dict(identity, cliPlatforms=d.targets(phase)), files))
        files[meta] = g["sha"](folder / meta)
        (folder / sums).write_bytes(cli["checksum_list"](files))
        files[sums] = g["sha"](folder / sums)
        hashes.update(files)
    for cpu in k.CPUS:
        (d.BASE / ("linux_" + cpu)).rename(d.BASE / cpu)
        proof.native(d.BASE / cpu, identity, run)
    manifest = d.assemble_registry(identity, frozen_chart=True)
    g["manifest_check"](manifest, VERSION, identity)
    return dict(source=identity, producer=run, draft=draft_id, inputs=expected,
                ids=ids, cliReports=receipts, assets=hashes, manifest=manifest,
                index=g["sha"](d.BASE / "bundle-index.json"))


def verify_producer(run, revision):
    item = g["gh"]("actions/runs/" + run)
    need(g["run_id"](item["id"]) == run and item["run_attempt"] == 1
         and item["head_sha"] == revision and item["head_branch"] == "main"
         and item["path"] == d.PATH and item["event"] == "workflow_dispatch"
         and item["status"] == "completed" and item["conclusion"] == "success"
         and item["actor"]["login"] == REVIEWER
         and item["head_repository"]["full_name"] == item["repository"]["full_name"] == REPO,
         "Require the original successful protected producer")
    jobs = g["gh"]("actions/runs/" + run + "/attempts/1/jobs?per_page=100")
    required = {"Prepare 090", "Review 090"} | {"Native 090 " + t for t in TARGETS.values()}
    passed = [j["name"] for j in jobs["jobs"] if j["conclusion"] == "success"]
    need(jobs["total_count"] == len(jobs["jobs"]) and len(passed) == len(required)
         and set(passed) == required, "Incomplete native producer")


def promote(identity, run, packet, snapshot):
    ref = identity["candidateSHA"]
    fresh, = preflight(identity, run)
    check_draft(fresh, identity, run)

    def assets(item):
        return sorted((a["id"], a["name"], a["state"], a["size"], a["digest"]) for a in item["assets"])

    need(fresh["id"] == snapshot["id"] and assets(fresh) == assets(snapshot), "Draft changed during review")
    g["check_frozen_index"](d.BASE, packet["index"])
    need(g["read"](d.BASE / "bundle/manifest.json") == packet["manifest"], "Manifest drift")
    hashes = packet["assets"]
    d.publish_registry(identity, packet["manifest"])
    subprocess.run([sys.executable, "-B", ".github/ci/verify-native-pulls.py",
                    d.BASE, d.BASE / "bundle/manifest.json", "--hosted"], check=True)
    ticket = d.release["create_draft"](VERSION, k.digest(k.encode(packet)), identity, ref, hashes)
    d.release["upload_plugins"](ticket, d.BASE / "assets", hashes)
    d.release["verify_assets"](d.release["draft"](ticket)["assets"], hashes)
    need(not g["git"](d.root, "ls-remote", "--tags", "https://github.com/" + REPO, "refs/tags/" + VERSION),
         "Tag appeared during promotion")
    notes = (f"IaC Stack Controller {VERSION}\n\nSource revision `{ref}`. Linux amd64 and arm64, Helm chart, "
             "controller and runner images. CLI for Linux, Windows and macOS on both architectures. "
             "Use the platform checksum files.\n\n"
             f"[Build](https://github.com/{REPO}/actions/runs/{run}) · "
             f"[Upgrade and rollback](https://github.com/{REPO}/blob/{ref}/docs/platform-090-en.md)")
    final = api("releases/" + str(ticket["draftID"]), "PATCH",
                dict(draft=False, prerelease=False, make_latest="true", body=notes))
    latest = g["gh"]("releases/latest")
    need(final["id"] == latest["id"] == ticket["draftID"] and latest["tag_name"] == VERSION
         and not latest["draft"] and not latest["prerelease"]
         and g["gh"]("commits/" + VERSION)["sha"] == ref, "Unexpected Latest or version tag")
    d.release["verify_assets"](latest["assets"], hashes)
    d.release["anonymous_assets"](VERSION, hashes)
    print("Verified", latest["html_url"])


def main(action):
    identity, run = context(action, os.environ)
    if action == "start":
        return open_review(identity, run)
    if action == "build":
        return build(identity)
    draft, = preflight(identity, run)
    check_draft(draft, identity, run)
    if action == "upload":
        key = target_key()
        digest = upload(draft, ROOT / bundle_name(key))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            print(key + "=" + digest, file=f)
    elif action == "review":
        output = ROOT / PACKET
        result = collect(identity, run, draft, json.loads(os.environ["RECEIPTS"]), False)
        output.write_bytes(k.encode(result))
        digest = upload(draft, output)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            print("Controller v0.9.0 • Review the draft and rights before authorizing publication.\n\n"
                  f"Producer `{run}`, revision `{identity['candidateSHA']}`, packet SHA-256 `{digest}`.", file=f)
    else:
        verify_producer(run, identity["candidateSHA"])
        packet = collect(identity, run, draft, os.environ["APPROVED_PACKET"], True)
        promote(identity, run, packet, draft)


if __name__ == "__main__":
    main(sys.argv[1])

# SPDX-License-Identifier: Apache-2.0
"""Controller 0.9 only. Independent native pairs, one reviewed promotion."""
import json
import os
from pathlib import PurePosixPath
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
MAX = 2**31 - 1
PACKET = "review.json"
ROOT = d.BASE.parent
REPO = g["REPO"]
PREFIX = "review-controller-090-"
REVIEWER = "DavidFerreira21"  # MAINTAINERS.md
JOBS = {"start": "open090", "build": "pack090", "upload": "pack090",
        "review": "review090", "evidence": "review090", "promote": "promote090"}


def targets(phase):
    need(phase in d.PHASES, "Unsupported producer")
    return {t.replace("/", "_"): t for t in d.targets(phase)}


def approvals(env, publish):
    selected = {}
    for phase in d.PHASES:
        value = env.get(phase.upper() + "_REVIEW", "")
        if not value and (not publish or phase == "darwin"):
            continue
        run, _, digest = value.partition(":")
        need(publish and re.fullmatch(r"[1-9][0-9]{0,18}", run) and g["HASH"].fullmatch(digest)
             and run != env["GITHUB_RUN_ID"] and run not in {pair[0] for pair in selected.values()},
             "Expected distinct approved run:SHA256 pairs for Linux, Windows and any selected macOS")
        selected[phase] = (run, digest)
    evidence = env.get("APPROVED_EVIDENCE", "")
    need(g["HASH"].fullmatch(evidence) if publish else not evidence, "Expected Linux evidence only on approval")
    return selected


def context(action, env):
    publish = action == "promote"
    need(env["VERSION"] == d.VERSION == VERSION and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
         and env["GITHUB_JOB"] == JOBS[action] and env["GITHUB_REPOSITORY"] == REPO
         and env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == REVIEWER
         and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_REF_PROTECTED"] == "true"
         and env["GITHUB_WORKFLOW_REF"] == REPO + "/" + d.PATH + "@refs/heads/main"
         and env["RUNNER_ENVIRONMENT"] == "github-hosted" and env["GITHUB_RUN_ATTEMPT"] == "1"
         and re.fullmatch(r"[1-9][0-9]{0,18}", env["GITHUB_RUN_ID"])
         and env["REVISION"] == env["GITHUB_SHA"] == env["GITHUB_WORKFLOW_SHA"]
         and env["REQUEST"] in (("publish-090",) if publish else d.PHASES),
         "Expected the first protected maintainer dispatch")
    source = g["source_id"](d.root)
    need(source["candidateSHA"] == env["REVISION"], "Checkout differs from dispatch")
    return dict(source, version=VERSION), approvals(env, publish)


def tag(phase, run):
    return PREFIX + phase + "-" + run


def preflight(identity, phase, producer):
    d.deployment_guard()
    ref = identity["candidateSHA"]
    need(g["gh"]("branches/main")["commit"]["sha"] == ref, "Protected main moved")
    return transport_candidates(ref, phase, producer)


def transport_candidates(ref, phase, producer):
    need(not g["git"](d.root, "ls-remote", "--tags", "https://github.com/" + REPO,
                       "refs/tags/" + VERSION, "refs/tags/" + tag(phase, producer)), "Tag collision")
    latest = g["gh"]("releases/latest")
    need(latest["tag_name"] == "v0.8.7" and not latest["draft"] and not latest["prerelease"],
         "Unexpected stable baseline")
    rows = json.loads(subprocess.check_output(["gh", "api", "--paginate", "--slurp",
                                             "repos/" + REPO + "/releases?per_page=100"],
                                             stderr=subprocess.DEVNULL))
    releases = [r for page in rows for r in page]
    need(not any(r["tag_name"] == VERSION for r in releases), "Inspect existing v0.9.0 release")
    # Refuse a second build of this pair at the same revision. Other systems
    # and historical transport drafts must not affect this producer.
    return [r for r in releases if r["tag_name"] == tag(phase, producer) or
            (r["tag_name"].startswith(tag(phase, "")) and r["target_commitish"] == ref)]


def check_draft(item, identity, phase, producer):
    need(item["draft"] is True and item["author"]["login"] == "github-actions[bot]"
         and item["target_commitish"] == identity["candidateSHA"] and item["tag_name"] == tag(phase, producer)
         and item["body"] == "Transport only. Never publish. Run " + producer,
         "Review draft changed")
    g["run_id"](item["id"])
    return item


def matrix(phase):
    return {"include": [
        dict(target=f"{phase}/{cpu}", cpu=cpu, runner=runner)
        for cpu, runner in zip(k.CPUS, d.RUNNERS[phase], strict=True)
    ]}


def open_review(identity, phase, producer):
    need(not preflight(identity, phase, producer), "Inspect existing review draft")
    item = api("releases", "POST", dict(tag_name=tag(phase, producer), target_commitish=identity["candidateSHA"],
               name="DO NOT PUBLISH - native review " + phase + " " + producer, draft=True,
               body="Transport only. Never publish. Run " + producer))
    check_draft(item, identity, phase, producer)
    fresh, = preflight(identity, phase, producer)
    need(fresh["id"] == item["id"] and not fresh["assets"], "Unexpected draft or assets")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        print("matrix=" + json.dumps(matrix(phase), separators=(",", ":")), file=f)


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
    need(targets(os.environ["REQUEST"]).get(key) == d.native_client.host() == os.environ["TARGET"], "Unexpected host")
    return key


def build(identity):
    need(not any(os.getenv(name) for name in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")),
         "Build cannot consume transport credentials")
    key = target_key()
    target = os.environ["TARGET"]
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


def collect(identity, phase, run, draft, expected, publish):
    pair = targets(phase)
    rows = {a["name"]: a for a in draft["assets"]}
    names = {bundle_name(key) for key in pair}
    if publish:
        names.add(PACKET)
        if phase == "linux":
            names.add(proof.FILE)
    need(len(rows) == len(draft["assets"]) and set(rows) == names, "Incomplete or extra outputs")
    if publish:
        approval = expected
        receipt = ROOT / phase / PACKET
        receipt.parent.mkdir()
        download(rows[PACKET], receipt, expected)
        packet = g["read"](receipt)
        need(packet["source"] == identity and packet["phase"] == phase and packet["producer"] == run
             and packet["draft"] == draft["id"],
             "Wrong review scope")
        expected = packet["inputs"]
    need(set(expected) == set(pair), "Missing native job receipt")
    for key, target in pair.items():
        archive = ROOT / bundle_name(key)
        download(rows[archive.name], archive, expected[key])
        unpack(archive, d.BASE / key, target, identity)
        archive.unlink()
    ids = {bundle_name(key): rows[bundle_name(key)]["id"] for key in pair}
    result = assemble(identity, phase, run, expected, draft["id"], ids)
    if publish:
        need(result == packet and proof.digest(result) == approval,
             "Review no longer matches the reconstructed release")
    if publish and phase == "linux":
        evidence = ROOT / proof.FILE
        download(rows[proof.FILE], evidence, os.environ["APPROVED_EVIDENCE"])
        summary = g["read"](evidence)
        need(proof.digest(summary) == os.environ["APPROVED_EVIDENCE"], "Noncanonical package evidence")
        proof.validate(summary, result)
    return result


def assemble(identity, phase, run, expected, draft_id, ids):
    folder = d.BASE / "assets"
    folder.mkdir(exist_ok=True)
    receipts = {}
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
    result = dict(source=identity, phase=phase, producer=run, draft=draft_id,
                  inputs=expected, ids=ids, cliReports=receipts, assets=files)
    if phase == "linux":
        for cpu in k.CPUS:
            (d.BASE / ("linux_" + cpu)).rename(d.BASE / cpu)
            proof.native(d.BASE / cpu, identity, run)
        manifest = d.assemble_registry(identity, frozen_chart=True)
        g["manifest_check"](manifest, VERSION, identity)
        result.update(manifest=manifest, index=g["sha"](d.BASE / "bundle-index.json"))
    return result


def verify_producer(run, revision, phase):
    item = g["gh"]("actions/runs/" + run)
    need(g["run_id"](item["id"]) == run and item["run_attempt"] == 1
         and item["head_sha"] == revision and item["head_branch"] == "main"
         and item["path"] == d.PATH and item["event"] == "workflow_dispatch"
         and item["status"] == "completed" and item["conclusion"] == "success"
         and item["actor"]["login"] == REVIEWER
         and item["head_repository"]["full_name"] == item["repository"]["full_name"] == REPO,
         "Require the original successful protected producer")
    jobs = g["gh"]("actions/runs/" + run + "/attempts/1/jobs?per_page=100")
    required = {"Prepare 090", "Review 090"} | {"Native 090 " + t for t in d.targets(phase)}
    passed = [j["name"] for j in jobs["jobs"] if j["conclusion"] == "success"]
    need(jobs["total_count"] == len(jobs["jobs"]) and len(passed) == len(required)
         and set(passed) == required, "Incomplete native producer")


def get_draft(identity, phase, run):
    rows = preflight(identity, phase, run)
    need(len(rows) == 1, "Expected one matching private draft")
    return check_draft(rows[0], identity, phase, run)


def snapshot(draft):
    return draft["id"], sorted((a["id"], a["name"], a["state"], a["size"], a["digest"])
                               for a in draft["assets"])


def promote(identity, selected):
    ref = identity["candidateSHA"]
    snapshots, hashes, packets = {}, {}, {}
    for phase, (run, digest) in selected.items():
        verify_producer(run, ref, phase)
        draft = get_draft(identity, phase, run)
        snapshots[phase] = snapshot(draft)
        review = collect(identity, phase, run, draft, digest, True)
        need(hashes.keys().isdisjoint(review["assets"]), "Conflicting platform assets")
        hashes.update(review["assets"])
        packets[phase] = review
    packet = packets["linux"]
    for phase, (run, _) in selected.items():
        need(snapshot(get_draft(identity, phase, run)) == snapshots[phase], "Draft changed during review")
    g["check_frozen_index"](d.BASE, packet["index"])
    need(g["read"](d.BASE / "bundle/manifest.json") == packet["manifest"], "Manifest drift")
    approval = proof.digest(dict(reviews=selected, evidence=os.environ["APPROVED_EVIDENCE"]))
    d.publish_registry(identity, packet["manifest"])
    subprocess.run([sys.executable, "-B", ".github/ci/verify-native-pulls.py",
                    d.BASE, d.BASE / "bundle/manifest.json", "--hosted"], check=True)
    finish_release(identity, selected, approval, hashes)


def finish_release(identity, selected, approval, hashes, *, recheck=None):
    ref = identity["candidateSHA"]
    options = {"fresh": True} if recheck is not None else {}
    ticket = d.release["create_draft"](VERSION, approval, identity, ref, hashes, **options)
    d.release["upload_plugins"](ticket, d.BASE / "assets", hashes)
    d.release["verify_assets"](d.release["draft"](ticket)["assets"], hashes)
    need(not g["git"](d.root, "ls-remote", "--tags", "https://github.com/" + REPO, "refs/tags/" + VERSION),
         "Tag appeared during promotion")
    labels = {"linux": "Linux", "windows": "Windows", "darwin": "macOS"}
    systems = ", ".join(labels[p] for p in selected)
    builds = " · ".join(f"[{labels[p]} build](https://github.com/{REPO}/actions/runs/{r})"
                        for p, (r, _) in selected.items())
    notes = (f"IaC Stack Controller {VERSION}\n\nSource revision {ref}. Linux amd64 and arm64, Helm chart, "
             f"controller and runner images. CLI for {systems} on both architectures. "
             f"Use the platform checksum files.\n\n{builds} · "
             f"[Upgrade and rollback](https://github.com/{REPO}/blob/{ref}/docs/platform-090-en.md)")
    if recheck is not None:
        recheck(ticket)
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
    identity, selected = context(action, os.environ)
    if action == "promote":
        return promote(identity, selected)
    phase, run = os.environ["REQUEST"], os.environ["GITHUB_RUN_ID"]
    if action == "start":
        return open_review(identity, phase, run)
    if action == "build":
        return build(identity)
    draft = get_draft(identity, phase, run)
    if action == "upload":
        key = target_key()
        digest = upload(draft, ROOT / bundle_name(key))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            print(key + "=" + digest, file=f)
    elif action == "review":
        output = ROOT / PACKET
        receipts = {k: v for k, v in json.loads(os.environ["RECEIPTS"]).items() if v}
        result = collect(identity, phase, run, draft, receipts, False)
        output.write_bytes(k.encode(result))
        digest = upload(draft, output)
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print("review=" + digest, file=f)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            print("Controller v0.9.0 • Review the draft and rights before authorizing publication.\n\n"
                  f"{phase}_review `{run}:{digest}`, revision `{identity['candidateSHA']}`.", file=f)

    elif action == "evidence":
        need(phase == "linux", "Only Linux carries package evidence")
        packet = g["read"](ROOT / PACKET)
        need(packet["source"] == identity and packet["producer"] == run and packet["phase"] == phase
             and packet["draft"] == draft["id"] and proof.digest(packet) == os.environ["REVIEW_SHA"],
             "Unexpected package review")
        expected = {bundle_name(k): v for k, v in packet["inputs"].items()}
        d.release["verify_assets"](draft["assets"], {**expected, PACKET: proof.digest(packet)})
        path = d.BASE / proof.FILE
        summary = g["read"](path)
        proof.validate(summary, packet)
        need(g["sha"](path) == proof.digest(summary), "Noncanonical package evidence")
        digest = upload(draft, path)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            print("Linux package checks passed. Review approved_evidence", digest, file=f)


if __name__ == "__main__":
    main(sys.argv[1])

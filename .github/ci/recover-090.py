# SPDX-License-Identifier: Apache-2.0
"""One incident, one release. No build, registry write or repair of partial releases."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/delivery"))
import hosted_090 as h

d, g, need = h.d, h.g, h.need
WORKFLOW = ".github/workflows/recover-090.yml"
FAILED = "53022949275"
JOB = 164180382817
PRODUCT = "a9a4388f424331988d95db924b5165f1f4cdeb76"
TREE = "6b5db6787ea46bfdb74fdc69aa22e685f5ff19f3"
APPROVAL = "edf792cccab3b0d79aa573960ea80e9245a595e375eab209e156462325c3c63c"
TRANSPORT = "af88b76da1cc7a26796b49776a3ec250c649c8b113e8f00fb27993031c13fb5e"
MANIFEST = "31aa674d613e0b5b6ec3f7b095a82ca33caa39dff04199b8914e83e5ca49eb33"
CONTROL_FILES = {WORKFLOW, ".github/ci/reviewed-release.py", ".github/ci/native-oci.py", ".github/ci/verify-native-pulls.py",
                 ".github/ci/recover-090.py", "tests/release/test_native_086.py",
                 "tests/release/test_recover_090.py", "tools/delivery/distribution.py",
                 "tools/delivery/hosted_090.py"}
IDENTITY = dict(version=h.VERSION, candidateSHA=PRODUCT, candidateTree=TREE)


def context(env):
    control = env["CONTROL_REVISION"]
    need(env["VERSION"] == d.VERSION == h.VERSION and env["REVISION"] == PRODUCT
         and env["CONFIRM_RECOVERY"] == FAILED and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
         and env["GITHUB_JOB"] == "recover090" and env["GITHUB_REPOSITORY"] == h.REPO
         and env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == h.REVIEWER
         and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_REF_PROTECTED"] == "true"
         and env["GITHUB_WORKFLOW_REF"] == h.REPO + "/" + WORKFLOW + "@refs/heads/main"
         and env["RUNNER_ENVIRONMENT"] == "github-hosted" and env["GITHUB_RUN_ATTEMPT"] == "1"
         and control == env["GITHUB_SHA"] == env["GITHUB_WORKFLOW_SHA"] != PRODUCT
         and g["git"](ROOT, "rev-parse", "HEAD") == control, "Unapproved control or product revision")
    selected = h.approvals(env, True)
    need(set(selected) == set(d.PHASES) and h.proof.digest(dict(
        reviews=selected, evidence=env["APPROVED_EVIDENCE"])) == APPROVAL, "Wrong incident receipts")
    need(g["git"](ROOT, "rev-parse", PRODUCT + "^{tree}") == TREE and
         g["git"](ROOT, "merge-base", PRODUCT, control) == PRODUCT and
         not g["git"](ROOT, "status", "--porcelain") and
         set(g["git"](ROOT, "diff", "--no-renames", "--name-only", PRODUCT, control).splitlines())
         == CONTROL_FILES, "Unexpected recovery delta")
    return selected


def incident(control, run):
    d.deployment_guard()
    need(g["gh"]("branches/main")["commit"]["sha"] == control, "Protected control moved")
    old = g["gh"]("actions/runs/" + FAILED)
    need(old["id"] == int(FAILED) and old["path"] == d.PATH and old["head_sha"] == PRODUCT
         and old["run_attempt"] == 1 and old["head_branch"] == "main" and old["event"] == "workflow_dispatch"
         and old["actor"]["login"] == old["triggering_actor"]["login"] == h.REVIEWER
         and old["repository"]["full_name"] == old["head_repository"]["full_name"] == h.REPO
         and old["status"] == "completed" and old["conclusion"] == "failure", "Unexpected incident")
    job = g["gh"]("actions/jobs/" + str(JOB))
    need(job["id"] == JOB and job["run_id"] == int(FAILED) and job["run_attempt"] == 1
         and job["head_sha"] == PRODUCT and job["name"] == "Publish 090"
         and job["conclusion"] == "failure" and
         [s["name"] for s in job["steps"] if s["conclusion"] == "failure"]
         == ["Run python3 -B tools/delivery/hosted_090.py promote"], "Unexpected failed step")
    runs = g["gh"]("actions/workflows/recover-090.yml/runs?event=workflow_dispatch&per_page=2")
    need(runs["total_count"] == 1 and len(runs["workflow_runs"]) == 1, "Recovery already attempted")
    item = runs["workflow_runs"][0]
    need(item["id"] == int(run) and item["head_sha"] == control and item["run_attempt"] == 1
         and item["path"] == WORKFLOW and item["head_branch"] == "main"
         and item["actor"]["login"] == item["triggering_actor"]["login"] == h.REVIEWER
         and item["status"] == "in_progress", "Wrong recovery run")


def transport(selected):
    drafts = {}
    for phase, (producer, _) in selected.items():
        h.verify_producer(producer, PRODUCT, phase)
        rows = h.transport_candidates(PRODUCT, phase, producer)
        need(len(rows) == 1, "Missing or duplicate transport")
        drafts[phase] = h.check_draft(rows[0], IDENTITY, phase, producer)
    check_snapshot(drafts)
    return drafts


def check_snapshot(drafts):
    need(all(a["uploader"]["login"] == "github-actions[bot]" for x in drafts.values() for a in x["assets"])
         and h.proof.digest({p: h.snapshot(x) for p, x in drafts.items()}) == TRANSPORT,
         "Transport changed since the failed publication")


def registry_tags(manifest):
    need(h.proof.digest(manifest) == MANIFEST, "Unexpected frozen manifest")
    refs = {"ghcr.io/iacstack/iacstack-controller:source-v0.9.0": manifest["source_oci_digest"]}
    for name, digest in manifest["digests"].items():
        ref = ("charts/iacstack-controller:0.9.0" if name == "chart" else "iacstack-" + name + ":v0.9.0")
        refs["ghcr.io/iacstack/" + ref] = digest
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, DOCKER_CONFIG=tmp)
        for tag, expected in refs.items():
            raw = subprocess.check_output(["oras", "manifest", "fetch", "--descriptor", tag], env=env)
            need(json.loads(raw)["digest"] == expected, "Registry tag missing or changed: " + tag)


def verify_published(manifest):
    registry_tags(manifest)
    path = d.BASE / "bundle/manifest.json"
    need(g["sha"](path) == MANIFEST, "Different manifest on disk")
    h.k.source["verify"](path, "iacstack")
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, DOCKER_CONFIG=tmp, VERSION=h.VERSION)
        subprocess.run(["helm", "pull", "oci://ghcr.io/iacstack/charts/iacstack-controller",
                        "--version", "0.9.0", "--destination", tmp], check=True, env=env)
        chart = Path(tmp) / d.CHART
        need(g["sha"](chart) == manifest["chart_archive_sha256"], "Public chart differs")
        subprocess.run(["bash", ".github/ci/check-native-chart.sh", chart, h.VERSION], check=True, env=env)
        subprocess.run([sys.executable, "-B", ".github/ci/verify-native-pulls.py",
                        d.BASE, path, "--hosted"], check=True, env=env)


def main():
    os.umask(0o077)
    env = os.environ
    selected = context(env)
    control, run = env["CONTROL_REVISION"], env["GITHUB_RUN_ID"]
    incident(control, run)
    drafts = transport(selected)
    assets, packets = {}, {}
    for phase, (producer, digest) in selected.items():
        packet = h.collect(IDENTITY, phase, producer, drafts[phase], digest, True)
        need(assets.keys().isdisjoint(packet["assets"]) and
             set(packet["assets"]) == d.asset_names(h.VERSION, phase), "Unexpected CLI asset set")
        packets[phase] = packet
        assets.update(packet["assets"])
    linux = packets["linux"]
    need(len(assets) == 12, "Require all three complete pairs")
    g["check_frozen_index"](d.BASE, linux["index"])
    verify_published(linux["manifest"])
    g["check_frozen_index"](d.BASE, linux["index"])
    need({f.name: g["sha"](f) for f in (d.BASE / "assets").iterdir()} == assets, "CLI files changed")
    incident(control, run)
    transport(selected)
    registry_tags(linux["manifest"])

    def before_publish(ticket):
        incident(control, run)
        registry_tags(linux["manifest"])
        current = {}
        for phase, (producer, _) in selected.items():
            h.verify_producer(producer, PRODUCT, phase)
            row = g["gh"]("releases/" + str(drafts[phase]["id"]))
            current[phase] = h.check_draft(row, IDENTITY, phase, producer)
        check_snapshot(current)
        latest = g["gh"]("releases/latest")
        need(latest["tag_name"] == "v0.8.7" and not latest["prerelease"] and not latest["draft"]
             and not g["git"](ROOT, "ls-remote", "--tags", "https://github.com/" + h.REPO,
                              "refs/tags/v0.9.0"), "Release state changed")
        d.release["verify_assets"](d.release["draft"](ticket)["assets"], assets)

    h.finish_release(IDENTITY, selected, APPROVAL, assets, recheck=before_publish)
    registry_tags(linux["manifest"])


if __name__ == "__main__":
    main()

# SPDX-License-Identifier: Apache-2.0
"""Offline control tests. Only synthetic files, never a registry or a release."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/delivery"))
import hosted_090 as h

d, k, cli = h.d, h.k, h.cli
V = h.VERSION
SHA = "1" * 40
IDENTITY = dict(version=V, candidateSHA=SHA, candidateTree="2" * 40)
ENC = k.encode
RUN = "131"


def image(cpu, target, members):
    def blob(value):
        raw = ENC(value)
        key = k.digest(raw)
        members[target + "/blobs/sha256/" + key] = raw
        return dict(size=len(raw), digest="sha256:" + key)
    config = blob(dict(os="linux", architecture=cpu, config=dict(Labels={
        "org.opencontainers.image.revision": SHA, "org.opencontainers.image.version": V})))
    runtime = blob(dict(config=config, layers=[blob([target, cpu])]))
    runtime["platform"] = dict(architecture=cpu, os="linux")
    statements = [blob(dict(subject=[dict(digest=dict(sha256=runtime["digest"][7:]))],
                            predicateType=kind, predicate=value)) for kind, value in [
                                ("https://spdx.dev/Document", dict(spdxVersion="fixture", packages=["demo"])),
                                ("https://slsa.dev/provenance/v1", dict(buildDefinition=[1], runDetails=[1]))]]
    for layer in statements:
        layer["mediaType"] = "application/vnd.in-toto+json"
    proof = blob(dict(config=blob({}), layers=statements))
    proof["annotations"] = {"vnd.docker.reference.type": "attestation-manifest",
                            "vnd.docker.reference.digest": runtime["digest"]}
    members[target + "/index.json"] = ENC(dict(manifests=[blob(dict(manifests=[runtime, proof]))]))
    members[target + "/oci-layout"] = ENC({"imageLayoutVersion": "1.0.0"})
    members[target + "-inventory.json"] = ENC(dict(config=config["digest"], revision=SHA,
                                                    target=target, platform="linux/" + cpu))


def native(target):
    system, cpu = target.split("/")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in cli["REQUIRED_NOTICES"]:
            z.writestr(name, "fixture")
        program = zipfile.ZipInfo(cli["executable"](system))
        program.external_attr = 0o100755 << 16
        z.writestr(program, b"fixture")
        z.writestr("go-build.txt", "\tpath\tgithub.com/iacstack/iac-stack-controller/cmd/iacstack\n"
                   f"\tbuild\tGOOS={system}\n\tbuild\tGOARCH={cpu}\n\tbuild\tCGO_ENABLED=0\n")
        z.writestr("provenance.json", ENC(dict(version=V, platform=target, source=SHA,
                   tree=IDENTITY["candidateTree"], binarySHA256=k.digest(b"fixture"), run=RUN, attempt="1")))
        for entry in z.infolist():
            if entry is not program:
                entry.external_attr = 0o100644 << 16
    members = {cli["filename"](V, target): buf.getvalue()}
    if system == "linux":
        for name in k.IMAGES:
            image(cpu, name, members)
    if target == "linux/amd64":
        archive = io.BytesIO()
        with tarfile.open(mode="w:gz", fileobj=archive) as t:
            for name, value in [("SOURCE_REVISION", SHA), ("SOURCE_VERSION", V)]:
                item = tarfile.TarInfo("source/" + name)
                item.size = len(value)
                t.addfile(item, io.BytesIO(value.encode()))
        members["iac-stack-controller_" + SHA + "_source.tar.gz"] = archive.getvalue()
        members[d.CHART] = b"test-chart"
        body = ENC(dict(layers=[dict(digest="sha256:" + k.digest(members[d.CHART]))]))
        members["chart/blobs/sha256/" + k.digest(body)] = body
        members["chart/index.json"] = ENC(dict(manifests=[dict(digest="sha256:" + k.digest(body))]))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in members.items():
            z.writestr(name, content)
    return buf.getvalue()


class Hosted090(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = dict(VERSION=V, REQUEST="prepare-090", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID=RUN,
                        GITHUB_REPOSITORY=h.REPO, GITHUB_JOB="open090", RUNNER_ENVIRONMENT="github-hosted",
                        GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF_PROTECTED="true", REVISION=SHA,
                        GITHUB_REF="refs/heads/main", GITHUB_WORKFLOW_SHA=SHA, GITHUB_SHA=SHA,
                        GITHUB_WORKFLOW_REF=h.REPO + "/" + d.PATH + "@refs/heads/main",
                        GITHUB_ACTOR=h.REVIEWER, GITHUB_TRIGGERING_ACTOR=h.REVIEWER,
                        PRODUCER_RUN="", APPROVED_PACKET="")
        for ctx in [patch.dict(os.environ, self.env), patch.object(d, "VERSION", V),
                    patch.object(d, "CHART", "iacstack-controller-0.9.0.tgz"),
                    patch.dict(h.g, source_id=lambda _: {a: b for a, b in IDENTITY.items() if a != "version"})]:
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_entry_and_rights(self):
        workflow = yaml.safe_load((d.root / d.PATH).read_text())
        jobs = workflow["jobs"]
        self.assertEqual({r["target"] for r in h.matrix()["include"]}, cli["SUPPORTED"])
        self.assertEqual(len({r["runner"] for r in h.matrix()["include"]}), 6)
        self.assertEqual(set(jobs["pack090"]["outputs"]), set(h.TARGETS))
        for action, job in h.JOBS.items():
            config = jobs[job]
            self.assertEqual(config["environment"], "controller-release")
            self.assertEqual(config["permissions"].get("packages"), "write" if action == "promote" else None)
            self.assertNotIn("upload-artifact", str(config))
            step, = [s for s in config["steps"] if s.get("run", "").endswith("hosted_090.py " + action)]
            if action == "build":
                self.assertNotIn("env", step)
            bad = dict(self.env, GITHUB_JOB=job, GITHUB_EVENT_NAME="pull_request")
            cmd = [sys.executable] + step["run"].split()[1:]
            proc = subprocess.run(cmd, env=bad, cwd=d.root, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("protected maintainer dispatch", proc.stderr)
        for name in ("select", "publish", "append"):
            self.assertIn("inputs.version != 'v0.9.0'", jobs[name]["if"])

    def test_exact_dispatch(self):
        self.assertEqual(h.context("start", self.env), (IDENTITY, RUN))
        for key, value in [("GITHUB_ACTOR","other"), ("GITHUB_RUN_ATTEMPT","2"), ("GITHUB_REF_PROTECTED","false"),
                           ("GITHUB_WORKFLOW_SHA","a"*40), ("GITHUB_REF","refs/heads/dev"),
                           ("APPROVED_PACKET","a"*64), ("PRODUCER_RUN","131"), ("GITHUB_EVENT_NAME","pull_request")]:
            with self.assertRaises(ValueError):
                h.context("start", dict(self.env, **{key: value}))
        env = dict(self.env, GITHUB_JOB="promote090", REQUEST="publish-090", GITHUB_RUN_ID="132",
                   PRODUCER_RUN=RUN, APPROVED_PACKET="a"*64)
        self.assertEqual(h.context("promote", env), (IDENTITY, RUN))
        for bad in [dict(APPROVED_PACKET=""), dict(APPROVED_PACKET="abc"), dict(PRODUCER_RUN="132"),
                    dict(PRODUCER_RUN=""), dict(REQUEST="prepare-090")]:
            with self.assertRaises(ValueError):
                h.context("promote", dict(env, **bad))

    def test_collision_before_any_write(self):
        with patch.object(d, "deployment_guard"), patch.dict(h.g, gh=lambda _: {"commit":{"sha":SHA}},
                 git=lambda *args:"existing"), patch.object(h,"api") as api, self.assertRaises(ValueError):
            try:
                h.open_review(IDENTITY, RUN)
            finally:
                api.assert_not_called()

    def test_denies_untrusted_content(self):
        for i, name in enumerate(["../file", "/tmp/file", "a\\b", "debug.log", "chart/index.json"]):
            path = self.root / str(i)
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(name, "test")
            with self.assertRaises(ValueError):
                h.unpack(path, self.root / ("out"+str(i)), "darwin/amd64", IDENTITY)

    def test_origin_and_platforms(self):
        run = dict(id=int(RUN), run_attempt=1, head_sha=SHA, head_branch="main",
                   head_repository=dict(full_name=h.REPO), repository=dict(full_name=h.REPO),
                   path=d.PATH, event="workflow_dispatch", status="completed", conclusion="success",
                   actor=dict(login=h.REVIEWER))
        names = ["Prepare 090", "Review 090"] + ["Native 090 " + t for t in h.TARGETS.values()]
        jobs = [dict(name=name, conclusion="success") for name in names]
        with patch.dict(h.g, gh=lambda path: dict(total_count=len(jobs),jobs=jobs) if "jobs" in path else run):
            h.verify_producer(RUN, SHA)
            for field, value in [("run_attempt",2), ("head_sha","f"*40), ("conclusion","failure")]:
                with patch.dict(run, {field:value}), self.assertRaises(ValueError):
                    h.verify_producer(RUN, SHA)
            jobs.pop()
            with self.assertRaises(ValueError):
                h.verify_producer(RUN, SHA)

    def test_recover_all_six_from_separate_disks(self):
        blobs = {}
        draft = dict(id=71, assets=[])
        expected = {}
        def add(name, data):
            key = len(blobs)+1
            blobs[str(key)] = data
            digest = k.digest(data)
            draft["assets"].append(dict(id=key, name=name, state="uploaded", size=len(data), digest="sha256:"+digest))
            return digest
        for key, target in h.TARGETS.items():
            expected[key] = add(h.bundle_name(key), native(target))

        def fixture(command, **kwargs):
            if command[0] == "gh":
                kwargs["stdout"].write(blobs[command[2].rsplit("/", 1)[-1]])
            else:
                self.assertEqual(command[:2], ["bash", ".github/ci/check-native-chart.sh"])

        def collect(directory, approval=None):
            base = self.root / directory
            base.mkdir()
            with patch.object(h,"ROOT",base), patch.object(d,"BASE",base/"distribution"), \
                    patch.object(subprocess,"run",fixture), patch.dict(os.environ, APPROVED_PACKET=approval or ""):
                return h.collect(IDENTITY, RUN, draft, approval or expected, approval is not None)
        result = collect("first")
        self.assertEqual(len(result["assets"]), 12)
        self.assertEqual(set(result["manifest"]["digests"]), set(k.IMAGES)|{"chart"})
        approval = add(h.PACKET, ENC(result))
        self.assertEqual(result, collect("second", approval))
        with self.assertRaises(ValueError):
            collect("bad-review", "9"*64)
        blobs["1"] = blobs["1"][:-1]+b"X"
        with self.assertRaises(ValueError):
            collect("bad-payload", approval)
        draft["assets"].pop(0)
        with self.assertRaises(ValueError):
            collect("missing", approval)


if __name__ == "__main__":
    unittest.main()

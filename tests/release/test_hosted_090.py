# SPDX-License-Identifier: Apache-2.0
"""Offline control tests. Only synthetic files, never a registry or a release."""
import io
import json
import os
from pathlib import Path
import runpy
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
import check_090 as check

d, k, cli = h.d, h.k, h.cli
V = h.VERSION
SHA = "1" * 40
IDENTITY = dict(version=V, candidateSHA=SHA, candidateTree="2" * 40)
ENC = k.encode
RUN = "131"


proof = h.proof
RAW = b"synthetic source"
INDEX = dict(goRuntimeNotices=[], files=[dict(path="demo", bytes=len(RAW), sha256=k.digest(RAW))],
             expectedArtifacts={key: ["demo"] for key in proof.IMAGES})
CRDS = dict(crdNames=["new", "old"], previousCRDNames=["old"])
MOCK_CLI = b"synthetic CLI"


def archive(files):
    output = io.BytesIO()
    with tarfile.open(mode="w:gz", fileobj=output) as t:
        for path, content in files.items():
            item = tarfile.TarInfo(path)
            item.size = len(content)
            t.addfile(item, io.BytesIO(content))
    return output.getvalue()


def source_tar(source):
    prefix = "source/corresponding-source-upstream/"
    return archive({"source/SOURCE_REVISION": SHA.encode(), "source/SOURCE_VERSION": V.encode(),
                    prefix+"demo": source, prefix+"SOURCEINDEX.json": ENC(INDEX),
                    prefix+"SHA256SUMS": (k.digest(RAW)+"  demo\n").encode(),
                    prefix+"DELIVERY.json": ENC(dict(indexSHA256=proof.digest(INDEX), files=1, bytes=len(RAW)))})


def installation(target, data):
    return dict(platform=target, version=V, candidateSHA=SHA, assetSHA256=k.digest(data), status="PASS",
                cleanInstall=True, pluginDiscovered=True, helpVerified=True, versionVerified=True)


def inventory(cpu, target, config):
    modules = h.g["read"](d.root / "licensing/go-modules.json")["modules"]
    notices = dict(goModules=len(modules), moduleLegalFiles=sum(len(x["legalFiles"]) for x in modules),
                   goRuntimeLegalFiles=0)
    root = d.root / "licensing/native"
    kubectl = h.g["read"](root / "kubectl.json")
    binaries = {"usr/local/bin/iacstack": k.digest(MOCK_CLI),
                "usr/local/bin/kubectl": kubectl["platforms"][cpu]["binarySHA256"],
                "usr/share/licenses/iacstack/kubectl-NOTICES.txt": kubectl["noticeSHA256"]}
    inv = dict(config=config, revision=SHA, target=target, platform="linux/"+cpu,
               binaries=binaries, notices=notices, packages=["demo"])
    if target in ("runner-terraform", "runner-opentofu"):
        engines = h.g["read"](root / "observed-images.json")["engines"]
        row, = [x for x in engines if x["engine"] == target[7:] and x["verifiedPlatform"] == "linux/"+cpu]
        inv["runtimeBinarySHA256"] = row["binarySHA256"]
    return inv


def image(cpu, target, members):
    def blob(value):
        raw = ENC(value)
        key = k.digest(raw)
        members[target + "/blobs/sha256/" + key] = raw
        return dict(size=len(raw), digest="sha256:" + key)
    config = blob(dict(target=target, os="linux", architecture=cpu, config=dict(Labels={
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
    members[target + "-inventory.json"] = ENC(inventory(cpu, target, config["digest"]))


def native(target, source=RAW):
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
    members["cli.json"] = ENC(dict(installation(target, buf.getvalue()), candidateTree=IDENTITY["candidateTree"],
                                   producerRunID=int(RUN), producerAttempt=1))
    if system == "linux":
        for name in k.IMAGES:
            image(cpu, name, members)
        members["producer.json"] = ENC(dict(IDENTITY, controlPlaneSHA=SHA, platform=target,
            scopeSHA256=proof.scope_digest(IDENTITY), producerRunID=int(RUN), producerAttempt=1,
            indexes={n: json.loads(members[n+"/index.json"])["manifests"][0]["digest"] for n in k.IMAGES},
            inventories={n: k.digest(members[n+"-inventory.json"]) for n in k.IMAGES}))
    if target == "linux/amd64":
        members["iac-stack-controller_" + SHA + "_source.tar.gz"] = source_tar(source)
        members[d.CHART] = archive({"iacstack-controller/"+n: (d.root/"charts/iacstack-controller"/n).read_bytes()
                                    for n in ("LICENSE", "NOTICE")})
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
        self.env = dict(VERSION=V, REQUEST="linux", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID=RUN,
                        GITHUB_REPOSITORY=h.REPO, GITHUB_JOB="open090", RUNNER_ENVIRONMENT="github-hosted",
                        GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF_PROTECTED="true", REVISION=SHA,
                        GITHUB_REF="refs/heads/main", GITHUB_WORKFLOW_SHA=SHA, GITHUB_SHA=SHA,
                        GITHUB_WORKFLOW_REF=h.REPO + "/" + d.PATH + "@refs/heads/main",
                        GITHUB_ACTOR=h.REVIEWER, GITHUB_TRIGGERING_ACTOR=h.REVIEWER,
                        LINUX_REVIEW="", WINDOWS_REVIEW="", DARWIN_REVIEW="", APPROVED_EVIDENCE="")
        for ctx in [patch.dict(os.environ, self.env), patch.object(d, "VERSION", V),
                    patch.object(d, "CHART", "iacstack-controller-0.9.0.tgz"),
                    patch.dict(h.g, source_id=lambda _: {a: b for a, b in IDENTITY.items() if a != "version"})]:
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_entry_and_rights(self):
        workflow = yaml.safe_load((d.root / d.PATH).read_text())
        jobs = workflow["jobs"]
        rows = [row for p in d.PHASES for row in h.matrix(p)["include"]]
        self.assertEqual({r["target"] for r in rows}, cli["SUPPORTED"])
        self.assertEqual(len({r["runner"] for r in rows}), 6)
        self.assertEqual(set(jobs["pack090"]["outputs"]), {t.replace("/", "_") for t in cli["SUPPORTED"]})
        self.assertIn("format('review-090-{0}', inputs.phase)", workflow["concurrency"]["group"])
        self.assertNotIn("needs", jobs["promote090"])
        for phase in d.PHASES:
            self.assertEqual([row["target"] for row in h.matrix(phase)["include"]], d.targets(phase))
        self.assertIn("inputs.phase != 'publish-090'", jobs["open090"]["if"])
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
        self.assertEqual(h.context("start", self.env), (IDENTITY, {}))
        for key, value in [("GITHUB_ACTOR","other"), ("GITHUB_RUN_ATTEMPT","2"), ("GITHUB_REF_PROTECTED","false"),
                           ("GITHUB_WORKFLOW_SHA","a"*40), ("GITHUB_REF","refs/heads/dev"),
                           ("APPROVED_EVIDENCE","a"*64), ("LINUX_REVIEW",RUN+":"+"a"*64), ("REQUEST","prepare-090"), ("GITHUB_EVENT_NAME","pull_request")]:
            with self.assertRaises(ValueError):
                h.context("start", dict(self.env, **{key: value}))
        env = dict(self.env, GITHUB_JOB="promote090", REQUEST="publish-090", GITHUB_RUN_ID="132",
                   LINUX_REVIEW=RUN+":"+"a"*64, WINDOWS_REVIEW="130:"+"c"*64, APPROVED_EVIDENCE="b"*64)
        self.assertEqual(h.context("promote", env),
                         (IDENTITY, {"linux": (RUN, "a"*64), "windows": ("130", "c"*64)}))
        for bad in [dict(LINUX_REVIEW=""), dict(LINUX_REVIEW="131:abc"), dict(WINDOWS_REVIEW="132:"+"a"*64),
                    dict(WINDOWS_REVIEW=""), dict(REQUEST="linux"), dict(APPROVED_EVIDENCE=""),
                    dict(APPROVED_EVIDENCE="abc"), dict(DARWIN_REVIEW=" "), dict(DARWIN_REVIEW=env["LINUX_REVIEW"])]:
            with self.assertRaises(ValueError):
                h.context("promote", dict(env, **bad))

    def test_collision_before_any_write(self):
        with patch.object(d, "deployment_guard"), patch.dict(h.g, gh=lambda _: {"commit":{"sha":SHA}},
                 git=lambda *args:"existing"), patch.object(h,"api") as api, self.assertRaises(ValueError):
            try:
                h.open_review(IDENTITY, "linux", RUN)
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
        names = ["Prepare 090", "Review 090"] + ["Native 090 " + t for t in d.targets("linux")]
        jobs = [dict(name=name, conclusion="success") for name in names]
        with patch.dict(h.g, gh=lambda path: dict(total_count=len(jobs),jobs=jobs) if "jobs" in path else run):
            h.verify_producer(RUN, SHA, "linux")
            with self.assertRaises(ValueError):
                h.verify_producer(RUN, SHA, "windows")
            with patch.dict(jobs[-1], conclusion="cancelled"), self.assertRaises(ValueError):
                h.verify_producer(RUN, SHA, "linux")
            for field, value in [("run_attempt",2), ("head_sha","f"*40), ("conclusion","failure")]:
                with patch.dict(run, {field:value}), self.assertRaises(ValueError):
                    h.verify_producer(RUN, SHA, "linux")
            jobs.pop()
            with self.assertRaises(ValueError):
                h.verify_producer(RUN, SHA, "linux")

    def test_producer_preserves_all_six_sanitized_reports(self):
        for target in cli["SUPPORTED"]:
            key = target.replace("/", "_")
            base = self.root / key
            base.mkdir()
            cpu = target.split("/")[1]
            plugin = cli["filename"](V, target)
            with zipfile.ZipFile(io.BytesIO(native(target))) as z:
                members = {name: z.read(name) for name in z.namelist()}

            def client(local, identity, platform):
                self.assertEqual((identity, platform), (IDENTITY, target))
                (local / "kubectl-plugin").mkdir(parents=True)
                (local / "kubectl-plugin" / plugin).write_bytes(members[plugin])
                row = installation(platform, members[plugin])
                h.g["write"](local / "cli.json", row)
                return row

            def package(command, **kwargs):
                if command[1] == ".github/ci/native-086.sh":
                    for name, data in members.items():
                        if name.split("/")[0] in k.IMAGES or name.endswith("-inventory.json"):
                            path = base / name
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.write_bytes(data)
                elif command[:2] == ["helm", "package"]:
                    for name, data in members.items():
                        if name in (plugin, "cli.json", "producer.json") or name.endswith("-inventory.json"):
                            continue
                        if name.split("/")[0] in k.IMAGES:
                            continue
                        path = base / "native-output" / cpu / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                else:
                    self.assertIn(command[1], (".github/ci/check-native-chart.sh", ".github/ci/hosted-prereqs.sh",
                                               "scripts/package-corresponding-source.sh"))

            env = dict(self.env, REQUEST=target.split("/")[0], TARGET=target, ARCH=cpu, GITHUB_JOB=h.JOBS["build"])
            with self.subTest(target=target), patch.dict(os.environ, env, clear=True), \
                    patch.object(h, "ROOT", base), patch.object(d.native_client, "host", return_value=target), \
                    patch.object(d.native_client, "build", client), patch.object(subprocess, "run", package), \
                    patch.dict(h.g["native_identity"].__globals__, git=lambda *args: SHA):
                h.main("build")
                with zipfile.ZipFile(base / h.bundle_name(key)) as transport:
                    self.assertEqual(transport.read("cli.json"), members["cli.json"])
                    if target.startswith("linux/"):
                        self.assertEqual(transport.read("producer.json"), members["producer.json"])

    def test_verifier_cli_refuses_another_checkout(self):
        review = self.root / h.PACKET
        h.g["write"](review, dict(source=IDENTITY))
        work = self.root / "other"
        cmd = [sys.executable, "-B", "tools/delivery/check_090.py", "--work", str(work),
               "--review-sha256", h.g["sha"](review), "prepare", "--downloads", str(self.root),
               "--trivy", str(self.root / "unused")]
        proc = subprocess.run(cmd, cwd=d.root, text=True, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Wrong packet or checkout", proc.stderr)
        self.assertFalse(work.exists())

    def test_install_receipts(self):
        data = b"client"
        target = "windows/arm64"
        base = installation(target, data)
        expected = proof.client(base, IDENTITY, target, RUN, k.digest(data))
        for change in [dict(cleanInstall=False), dict(pluginDiscovered=False), dict(helpVerified=False),
                       dict(versionVerified=False), dict(platform="linux/amd64"), dict(status="FAIL"),
                       dict(assetSHA256="f"*64), dict(producerRunID=222), dict(candidateSHA="f"*40),
                       dict(candidateTree="f"*40), dict(producerAttempt=2), dict(log="private")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                proof.client(dict(expected, **change), IDENTITY, target, RUN, k.digest(data), sealed=True)

    def stage(self, source=RAW):
        # Use the real verifier on a one-file source index and eight synthetic OCI layouts.
        original = runpy.run_path

        def modules(path, *args, **kwargs):
            mod = original(path, *args, **kwargs)
            if Path(path).name == "collect-native-runner-sources.py":
                mod["delivery_index"] = lambda _: INDEX
            return mod
        self.archives = self.root / "downloads"
        self.archives.mkdir()
        self.draft = dict(id=71, assets=[])
        self.expected = {key: self.add(h.bundle_name(key), native(target, source)) for key, target in h.targets("linux").items()}
        self.scanner = self.root / "trivy.tar.gz"
        self.scanner.write_bytes(archive({"trivy": b"fixture"}))
        for ctx in [patch.object(runpy, "run_path", modules), patch.object(subprocess, "run", self.process),
                    patch.object(d, "BASE", self.root / "work"),
                    patch.dict(h.g, git=lambda *args: proof.BASELINE, crd_inventory=lambda *args: CRDS,
                               scanner_pin=lambda _: ("0.76.2", h.g["sha"](self.scanner)))]:
            ctx.start()
            self.addCleanup(ctx.stop)

    def add(self, name, data):
        (self.archives / name).write_bytes(data)
        checksum = k.digest(data)
        self.draft["assets"].append(dict(id=len(self.draft["assets"])+1, name=name, state="uploaded",
                                         size=len(data), digest="sha256:"+checksum))
        return checksum

    def process(self, command, **kwargs):
        if command[0] == "gh":
            name = self.draft["assets"][int(command[2].rsplit("/", 1)[-1])-1]["name"]
            kwargs["stdout"].write((self.archives / name).read_bytes())
        elif Path(command[0]).name == "trivy":
            if command[1] == "--version":
                return subprocess.CompletedProcess(command, 0, stdout="Version: 0.76.2\n")
            self.assertEqual(command[1:3], ["image", "--input"])
            name = Path(command[3]).name
            cpu = command[5].split("/")[1]
            # Use only the actual input layout, like a scanner ignoring --platform.
            view = Path(command[3])
            desc, = h.g["read"](view / "index.json")["manifests"]
            self.assertEqual(desc["platform"], {"os": "linux", "architecture": cpu})
            runtime = view / "blobs/sha256" / desc["digest"][7:]
            self.assertEqual(h.g["sha"](runtime), desc["digest"][7:])
            config = h.g["read"](runtime)["config"]["digest"]
            results = [dict(Target=name, Private="sensitive")]
            if name != "controller":
                results.append(dict(Target="usr/local/bin/kubectl", Type="gobinary", Packages=[dict(Name="stdlib")]))
            h.g["write"](Path(command[-1]), dict(SchemaVersion=2, Metadata=dict(ImageID=config), Results=results))
        elif len(command) > 2 and command[2] == ".github/ci/verify-native-pulls.py":
            self.assertIn("--hosted", command)
        else:
            self.assertEqual(command[:2], ["bash", ".github/ci/check-native-chart.sh"])

    def collect(self, directory, approval=None, evidence=""):
        base = self.root / directory
        base.mkdir()
        with patch.object(h,"ROOT",base), patch.object(d,"BASE",base/"distribution"), \
                patch.dict(os.environ, APPROVED_EVIDENCE=evidence):
            return h.collect(IDENTITY, "linux", RUN, self.draft, approval or self.expected, approval is not None)

    def test_source_payload_rejected_even_with_fresh_zip_hash(self):
        self.stage(source=b"X"+RAW[1:])
        with self.assertRaisesRegex(ValueError, "Source payload checksum mismatch"):
            self.collect("changed-source")

    def prepare(self):
        self.stage()
        packet = self.collect("first")
        approval = self.add(h.PACKET, ENC(packet))
        args = ["--review-sha256", approval, "--work", str(d.BASE)]
        start = ["prepare", "--downloads", str(self.archives), "--trivy", str(self.scanner)]
        with self.assertRaisesRegex(ValueError, "Wrong packet"):
            check.main([x if x != approval else "3"*64 for x in args] + start)
        check.main(args + start)
        return packet, args+["verify"]

    def cases(self):
        inputs = h.g["read"](d.BASE / "acceptance-inputs.json")
        (d.BASE / "acceptance-cli/iacstack").write_bytes(MOCK_CLI)
        for name, case in proof.CASES.items():
            crds = dict(old="sensitive-uid", new="sensitive-other")
            row = dict(case, id=name, inputsSHA256=proof.digest(inputs), manifestSHA256=inputs["manifestSHA256"],
                       digests=inputs["digests"], chartSHA256=inputs["chartSHA256"], cliSHA256=inputs["cliSHA256"],
                       observedConfigs={k: v["config"] for k, v in inputs["images"].items()},
                       ready=True, cleanupComplete=True, status="PASS", assertionsComplete=True, exitCode=0,
                       crdUIDs=crds, crds=len(crds))
            if case["mode"] == "upgrade-rollback":
                state = dict(uid="sensitive", lineage="sensitive", stateSHA256="c"*64)
                row.update(previousVersion=proof.PREVIOUS, previousSHA=proof.BASELINE,
                           before=state, upgraded=state, rolledBack=state, restored=state,
                           rollbackReady=True, identityPreserved=True, rollbackComplete=True,
                           previousCRDUIDs=dict(old=crds["old"]), previousCRDs=1,
                           rolledBackCRDUIDs=crds, restoredCRDUIDs=crds)
            h.g["write"](d.BASE / "cases" / (name+".json"), row)

    def test_recover_linux_pair_from_separate_disks(self):
        result, args = self.prepare()
        self.assertEqual(len(result["assets"]), 4)
        self.assertEqual(set(result["manifest"]["digests"]), set(k.IMAGES)|{"chart"})
        self.assertEqual(set(result["cliReports"]), set(d.targets("linux")))
        for target, entry in result["cliReports"].items():
            self.assertEqual(entry["sha256"], proof.digest(entry["report"]))
            self.assertEqual(entry["report"]["assetSHA256"], result["assets"][cli["filename"](V,target)])
        source = result["manifest"]["upstream_sources"]
        self.assertEqual(source["source_index_sha256"], proof.digest(INDEX))
        path = d.BASE / "bundle" / source["file"]
        self.assertEqual(source["sha256"], h.g["sha"](path))
        self.assertEqual(set(h.g["read"](path)["images"]), proof.IMAGES)
        approval = proof.digest(result)
        with self.assertRaisesRegex(ValueError, "Incomplete or extra"):
            self.collect("missing-evidence", approval)
        with self.assertRaises(ValueError):
            check.main(args)
        self.assertFalse((d.BASE / proof.FILE).exists())
        self.cases()
        check.main(args)
        check.main(args)
        data = (d.BASE / proof.FILE).read_bytes()
        self.assertNotIn(b"sensitive", data)
        evidence = self.add(proof.FILE, data)
        self.assertEqual(result, self.collect("second", approval, evidence))
        with self.assertRaises(ValueError):
            self.collect("bad-review", "9"*64, evidence)
        with self.assertRaises(ValueError):
            self.collect("bad-evidence", approval, "9"*64)
        path = self.archives / h.bundle_name("linux_amd64")
        path.write_bytes(path.read_bytes()[:-1]+b"X")
        with self.assertRaises(ValueError):
            self.collect("bad-payload", approval, evidence)
        self.draft["assets"].pop(0)
        with self.assertRaises(ValueError):
            self.collect("missing", approval, evidence)

    def test_review_dispatch_and_sanitized_linux_upload(self):
        self.stage()
        receipts = {key: "" for phase in d.PHASES for key in h.targets(phase)}
        env = dict(GITHUB_JOB="review090", RECEIPTS=json.dumps(dict(receipts, **self.expected)),
                   GITHUB_OUTPUT=str(self.root / "output"), GITHUB_STEP_SUMMARY=str(self.root / "summary"))
        def upload(draft, path):
            self.assertIs(draft, self.draft)
            return self.add(path.name, path.read_bytes())
        with patch.dict(os.environ, env), patch.object(h, "ROOT", self.root), \
                patch.object(h, "get_draft", return_value=self.draft), patch.object(h, "upload", upload):
            h.main("review")
            packet = h.g["read"](self.root / h.PACKET)
            digest = proof.digest(packet)
            self.assertEqual((self.root / "output").read_text().strip(), "review=" + digest)
            self.assertEqual(packet["inputs"], self.expected)
            for folder in ("cases", "acceptance-cli", "security"):
                (d.BASE / folder).mkdir()
            h.g["write"](d.BASE / "acceptance-inputs.json", proof.inputs(packet))
            check.scan(packet, self.scanner)
            self.cases()
            check.verify(packet)
            with patch.dict(os.environ, REVIEW_SHA="0"*64), self.assertRaises(ValueError):
                h.main("evidence")
            with patch.dict(os.environ, REVIEW_SHA=digest):
                h.main("evidence")
            self.assertNotIn(b"sensitive", (self.archives / proof.FILE).read_bytes())
            self.assertEqual({a["name"] for a in self.draft["assets"]},
                             {h.PACKET, proof.FILE, "native-linux-amd64.zip", "native-linux-arm64.zip"})

    def test_kind_requires_actual_runtime_identity_and_preserved_state(self):
        import kind_090 as lab
        image = "test:v0.9.0"
        token = "sha256:"+"7"*64
        status = dict(name="run", imageID=token, state={"terminated": {"exitCode": 0}})
        pod = dict(metadata=dict(uid="live-uid"), spec=dict(containers=[dict(name="run", image=image)]),
                   status=dict(containerStatuses=[status]))
        with patch.object(lab.lab, "k", side_effect=lambda *a: json.dumps(dict(items=[pod]))), \
             patch.object(lab, "run", return_value=json.dumps(dict(status=dict(id=token)))) as inspect:
            self.assertEqual(lab.observed("node", image, "ns", "runner")[0]["config"], token)
            inspect.assert_called_with("docker", "exec", "node", "crictl", "inspecti", "-o", "json", token)
            with patch.dict(status, state={"terminated": {"exitCode": 2}}), self.assertRaises(ValueError):
                lab.observed("node", image, "ns", "runner")
        states = ["alpha 2", "f"*64+"  /state/platform-system/hello-stack/first/terraform.tfstate",
                  "beta 3", "e"*64+"  /state/platform-system/web-stack/second/terraform.tfstate"]
        snapshot = ({}, [("first",), ("second",)], "\n".join(states))
        self.assertEqual(lab.state(snapshot, "tofu")["lineage"], "alpha")
        self.assertEqual(lab.state(snapshot, "terraform")["stateSHA256"], "e"*64)
        with self.assertRaises(ValueError):
            lab.state(({}, [("wrong",), ("second",)], snapshot[2]), "tofu")

    def test_independent_draft_selection(self):
        def item(phase, run):
            return dict(tag_name=h.tag(phase, run), id=int(run), target_commitish=SHA, draft=True,
                        author=dict(login="github-actions[bot]"), body="Transport only. Never publish. Run " + run)
        linux, darwin = item("linux", RUN), item("darwin", "121")
        legacy = dict(tag_name=h.PREFIX + "120", assets=[{"name": "incomplete"}])
        catalog = [[legacy, darwin, item("windows", "122"), linux]]
        def gh(path):
            if path == "branches/main":
                return dict(commit=dict(sha=SHA))
            return dict(tag_name=proof.PREVIOUS, draft=False, prerelease=False)
        with patch.object(d, "deployment_guard"), patch.dict(h.g, gh=gh, git=lambda *args: ""), \
             patch.object(subprocess, "check_output", side_effect=lambda *a, **kw: ENC(catalog)):
            self.assertEqual(h.get_draft(IDENTITY, "linux", RUN), linux)
            with patch.object(h, "api") as create, self.assertRaises(ValueError):
                h.open_review(IDENTITY, "linux", "123")
            create.assert_not_called()
            with patch.dict(darwin, target_commitish="f"*40):
                self.assertEqual(h.preflight(IDENTITY, "darwin", "123"), [])
            with self.assertRaises(ValueError):
                h.get_draft(IDENTITY, "windows", RUN)
            with self.assertRaises(ValueError):
                h.check_draft(dict(linux, target_commitish="0"*40), IDENTITY, "linux", RUN)
            with self.assertRaises(ValueError):
                h.check_draft(darwin, IDENTITY, "linux", RUN)

    def test_no_mixed_platform_or_producer(self):
        self.stage()
        with patch.object(d.native_client, "host", return_value="windows/amd64"), \
             patch.dict(os.environ, TARGET="windows/amd64"), self.assertRaises(ValueError):
            h.target_key()
        key = "linux_arm64"
        name = h.bundle_name(key)
        for i, (platform, run, sha) in enumerate([("windows/arm64", RUN, SHA), ("linux/arm64", "133", SHA),
                                                  ("linux/arm64", RUN, "c"*40)]):
            with patch.dict(native.__globals__, RUN=run, SHA=sha):
                raw = native(platform)
            (self.archives / name).write_bytes(raw)
            self.expected[key] = k.digest(raw)
            self.draft["assets"][1].update(digest="sha256:" + k.digest(raw), size=len(raw))
            with self.assertRaises(ValueError):
                self.collect("crossed-" + str(i))
        self.add("native-darwin-arm64.zip", b"extra")
        with self.assertRaisesRegex(ValueError, "Incomplete or extra"):
            self.collect("extra")

    def test_publication_with_and_without_macos(self):
        packet, args = self.prepare()
        self.cases()
        check.main(args)
        evidence = self.add(proof.FILE, (d.BASE / proof.FILE).read_bytes())
        runs = {"linux": RUN, "windows": "132", "darwin": "133"}
        drafts = {"linux": self.draft}
        folders = {"linux": self.archives}
        pins = {"linux": proof.digest(packet)}
        def read_asset(row, path, digest):
            phase = next(p for p, x in drafts.items() if any(a is row for a in x["assets"]))
            data = (folders[phase] / path.name).read_bytes()
            self.assertEqual(k.digest(data), digest)
            h.d.release["verify_assets"]([row], {path.name: digest})
            path.write_bytes(data)
        for phase in ("windows", "darwin"):
            run = runs[phase]
            folder = self.root / phase
            folder.mkdir()
            folders[phase] = self.archives = folder
            drafts[phase] = self.draft = dict(id=int(run), assets=[])
            with patch.dict(native.__globals__, RUN=run):
                expected = {key: self.add(h.bundle_name(key), native(target)) for key, target in h.targets(phase).items()}
            with patch.object(h, "ROOT", self.root), patch.object(d, "BASE", folder/"build"), \
                 patch.object(h, "download", read_asset):
                result = h.collect(IDENTITY, phase, run, self.draft, expected, False)
                self.assertNotIn("manifest", result)
                self.assertEqual(set(result["cliReports"]), set(d.targets(phase)))
                pins[phase] = self.add(h.PACKET, ENC(result))
        env = dict(GITHUB_JOB="promote090", REQUEST="publish-090", GITHUB_RUN_ID="211", APPROVED_EVIDENCE=evidence,
                   LINUX_REVIEW=RUN+":"+pins["linux"], WINDOWS_REVIEW="132:"+pins["windows"])
        def invoke(destination, mac=False):
            folder = self.root / destination
            folder.mkdir()
            current = dict(env, DARWIN_REVIEW="133:"+pins["darwin"] if mac else "")
            with patch.object(h, "ROOT", folder), patch.object(d, "BASE", folder/"build"), \
                 patch.dict(os.environ, current):
                h.main("promote")
        def get(identity, phase, run):
            self.assertEqual((identity, run), (IDENTITY, runs[phase]))
            return drafts[phase]
        latest = dict(draft=False, prerelease=False, id=555, tag_name=V, html_url="test")
        def stage(ticket, folder, hashes):
            self.assertEqual(set(hashes), {path.name for path in folder.iterdir()})
            latest["assets"] = [dict(name=name, state="uploaded", digest="sha256:"+h.g["sha"](folder / name))
                                for name in hashes]
        def git(*args):
            return proof.BASELINE if "rev-parse" in args else ""
        with patch.object(h, "download", read_asset), patch.object(h, "verify_producer") as origin, \
             patch.object(h, "get_draft", get), patch.object(d, "publish_registry") as registry, \
             patch.object(h, "api", return_value=latest) as publish, \
             patch.dict(h.g, git=git, gh=lambda path: latest if path == "releases/latest" else dict(sha=SHA)), \
             patch.dict(d.release, create_draft=lambda *a: dict(draftID=555), upload_plugins=stage,
                        draft=lambda ticket: latest, anonymous_assets=lambda *a: None):
            for phase in d.PHASES:
                with patch.dict(drafts[phase], assets=drafts[phase]["assets"][:-1]), self.assertRaises(ValueError):
                    invoke("missing-" + phase, phase == "darwin")
                registry.assert_not_called()
                publish.assert_not_called()
            for mac in (False, True):
                origin.reset_mock()
                invoke("release-" + str(mac), mac)
                included = d.PHASES if mac else ("linux", "windows")
                self.assertEqual([call.args for call in origin.call_args_list], [(runs[x], SHA, x) for x in included])
                names = {a["name"] for a in latest["assets"]}
                self.assertEqual(names, {cli["filename"](V,t) for x in included for t in d.targets(x)}
                                 | {name for x in included for name in d.metadata_names(x)})
                self.assertEqual("macOS" in publish.call_args.args[2]["body"], mac)
                registry.assert_called_with(IDENTITY, packet["manifest"])

    def test_install_upgrade_and_rollback_must_match(self):
        _, args = self.prepare()
        self.cases()
        path = d.BASE / "cases/upgrade-rollback-argo-tofu.json"
        original = h.g["read"](path)
        for change in [dict(chartSHA256="e"*64), dict(inputsSHA256="f"*64), dict(ready=False),
                       dict(previousSHA="f"*40), dict(rolledBackCRDUIDs={}), dict(rollbackReady=False),
                       dict(restored={}), dict(upgraded={}), dict(identityPreserved=False),
                       dict(observedConfigs={"controller":"wrong"}), dict(cleanupComplete=False),
                       dict(previousCRDUIDs={"old":"other"}), dict(exitCode=1)]:
            path.write_bytes(ENC(dict(original, **change)))
            with self.subTest(change=change), self.assertRaises(ValueError):
                check.main(args)
        path.write_bytes(ENC(original))
        (d.BASE / "acceptance-cli/iacstack").write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "package inputs changed"):
            check.main(args)
        self.assertFalse((d.BASE / proof.FILE).exists())

    def test_scan_and_binding_rejections(self):
        packet, args = self.prepare()
        self.cases()
        check.main(args)
        summary = h.g["read"](d.BASE / proof.FILE)
        self.assertEqual(set(summary["scans"]), proof.IMAGES)
        self.assertEqual(set(summary["cases"]), set(proof.CASES))
        for field, change in [
            (summary["scans"]["arm64/controller"], dict(critical=1, status="REVIEW")),
            (summary["scans"]["amd64/controller"], dict(highFixable=1, status="REVIEW")),
            (summary["scans"]["arm64/runner-terraform"], dict(config="wrong")),
            (summary["scans"]["amd64/runner-ansible"], dict(highFixable=1, status="REVIEW")),
            (summary["binding"], dict(reviewSHA256="a"*64)),
            (summary["scanner"], dict(version="other")),
            (summary["cases"]["install-tekton-tofu"], dict(ready=False)),
            (summary["cases"]["upgrade-rollback-argo-tofu"], dict(rollbackReady=False)),
            (summary, dict(log="private")),
        ]:
            with patch.dict(field, change), self.assertRaises(ValueError):
                proof.validate(summary, packet)
        for group in ["scans", "cases"]:
            with patch.dict(summary[group], clear=True), self.assertRaises(ValueError):
                proof.validate(summary, packet)
        runner = d.BASE / "security/arm64-runner-terraform.json"
        before = runner.read_bytes()
        raw = h.g["read"](runner)
        raw["Results"].pop()
        runner.write_bytes(ENC(raw))
        with self.assertRaisesRegex(ValueError, "omitted kubectl"):
            check.main(args)
        runner.write_bytes(before)
        path = d.BASE / "security/amd64-controller.json"
        raw = h.g["read"](path)
        raw["Results"][0]["Vulnerabilities"] = [dict(Severity="HIGH", FixedVersion="1"), dict(Severity="CRITICAL")]
        self.assertEqual(proof.summarize_scan(raw, raw["Metadata"]["ImageID"]), dict(critical=1, highFixable=1, status="REVIEW"))
        path.write_bytes(ENC(raw))
        with self.assertRaisesRegex(ValueError, "Changed private"):
            check.main(args)
        raw["Metadata"]["ImageID"] = "wrong"
        path.write_bytes(ENC(raw))
        with self.assertRaisesRegex(ValueError, "Trivy results"):
            check.main(args)


if __name__ == "__main__":
    unittest.main()

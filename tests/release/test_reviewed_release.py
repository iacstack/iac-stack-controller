# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
b = runpy.run_path(str(ROOT / ".github/ci/reviewed-release.py"))
s = runpy.run_path(str(ROOT / ".github/ci/scope.py"))
g, repo = b["gate"], b["REPO"]
version, head = "v1.2.3", "a"*40
ticket = dict(version=version, packet="b"*64, candidateSHA=head, draftID=12, runID=77, attempt=2)
draft = dict(tag_name=version, draft=True, author={"login": "github-actions[bot]"},
             target_commitish=head, body="Pending approved promotion " + ticket["packet"], assets=[])


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_round_trip(self):
        src = self.root / "private"
        for name in b["FILES"]:
            (src/name).parent.mkdir(parents=True, exist_ok=True)
            if name != "bundle-index.json":
                g["write"](src/name, {"name": name})
        blob = b"archive"
        h = hashlib.sha256(blob).hexdigest()
        p = src/"bundle/source-oci/blobs/sha256"/h
        p.parent.mkdir(parents=True)
        p.write_bytes(blob)
        (src/"bundle/source.tar.gz").write_bytes(blob)
        g["write"](src/"bundle/manifest.json", dict(source_archive="source.tar.gz", source_archive_sha256=h))
        g["write"](src/"bundle-index.json", {"files": g["inventory"](src/"bundle")})
        (src/"private.log").write_bytes(b"never transfer")
        archive = self.root/"first.tar"
        expected = b["pack"](src, archive)
        self.assertEqual(expected, b["pack"](src, self.root/"second.tar"))
        out = self.root/"restored"
        packet = b["sha"](src/"review-packet.json")
        b["unpack"](archive, expected, out, packet)
        self.assertFalse((out/"private.log").exists())
        self.assertEqual(g["inventory"](out/"bundle"), g["inventory"](src/"bundle"))
        with self.assertRaises(ValueError):
            b["unpack"](archive, expected, self.root/"wrong", "0"*64)
        with self.assertRaises(ValueError):
            b["unpack"](archive, "0"*64, self.root/"broken", packet)

    def test_unsafe_member(self):
        for i, name in enumerate(["../report", "/etc/file", "bundle/../other", "reports/token", "bundle/link"]):
            archive = self.root/str(i)
            with tarfile.open(archive, "w") as t:
                info = tarfile.TarInfo(name)
                if name.endswith("link"):
                    info.type = tarfile.SYMTYPE
                t.addfile(info, io.BytesIO())
            with self.assertRaisesRegex(ValueError, "Invalid, linked"):
                b["unpack"](archive, b["sha"](archive), self.root/("out"+str(i)), ticket["packet"])

    def test_wrong_draft_or_recipient(self):
        for dirty in [dict(draft=False), dict(target_commitish="c"*40), dict(body="other"),
                      dict(author={"login": "someone"}), dict(tag_name="v1.1.0")]:
            with patch.dict(b["draft"].__globals__, api=lambda *_: dict(draft, **dirty)):
                with self.assertRaises(ValueError):
                    b["draft"](ticket)
        with patch.dict(b["send"].__globals__, api=lambda *_: {"path": "fork.yml"}):
            with self.assertRaisesRegex(ValueError, "active reviewed"):
                b["send"](None, ticket, {}, head)

    def test_foreign_asset_blocks_latest(self):
        with patch.dict(os.environ, DRAFT_ID="12"), patch.dict(
                b["publish"].__globals__, draft=lambda _: {"assets": [{"name": "unexpected"}]}):
            with self.assertRaisesRegex(ValueError, "transfer assets"):
                b["publish"](ticket, ticket["packet"], head)

    def test_tag_collision_blocks_publication(self):
        with patch.dict(os.environ, DRAFT_ID="12"), patch.dict(g, git=lambda *_: "tag"), patch.dict(
                b["publish"].__globals__, draft=lambda _: draft):
            with self.assertRaisesRegex(ValueError, "Tag appeared"):
                b["publish"](ticket, ticket["packet"], head)

    def test_real_ephemeral_key(self):
        self.assertTrue(shutil.which("gpg"))
        work = self.root
        with patch.dict(os.environ, GITHUB_RUN_ID="77", GITHUB_RUN_ATTEMPT="2"), patch.dict(
                b["open_draft"].__globals__, api=lambda *args: [dict(draft, id=12)] if
                args[0].startswith("releases?") else draft), patch.dict(g, git=lambda *_: ""):
            b["open_draft"](work, version, ticket["packet"], ticket, head)
        key = work/"pub.asc"
        key.write_text(b["read"](work/"ticket.json")["key"])
        self.assertIn("PUBLIC KEY BLOCK", key.read_text())
        data = work/"data"
        data.write_bytes(b"transfer test")
        encrypted = work/"encrypted"
        b["crypto"](work/"sender", "--compress-algo", "none", "--recipient-file", key,
                    "--output", encrypted, "--encrypt", data)
        self.assertEqual(b["crypto"](work/"keys", "--max-output", "64", "--decrypt", encrypted), data.read_bytes())

    def test_exact_g1_only(self):
        check = s["verified_release_pr"]
        def ref(name):
            return dict(ref=name, repo={"full_name": repo}, sha=head)
        event = {"pull_request": dict(base=ref("main"), head=ref("test/release-homologation"))}
        run = dict(id=77, head_sha=head, head_branch="test/release-homologation", conclusion="success",
                   event="workflow_dispatch", path=s["KIND_WORKFLOW"], head_repository={"full_name": repo})
        scope = dict(status="approved", gate="G1", candidateSHA=head, candidateTree="tree")
        response = {"workflow_runs": [run], "jobs": [dict(name="Kind / "+t+" / "+group, conclusion="success")
                    for t in ("terraform", "tofu") for group in
                    ("governance", "independent", "lifecycle", "recovery", "active-execution", "adoption")]}
        scope["qualification"] = [dict(environment="Kind", event="workflow_dispatch",
                                       branch=run["head_branch"], jobName=j["name"]) for j in response["jobs"]]
        def git(cmd, *args):
            return {"ls-tree": "licensing/release-scopes/v1.2.3.json", "show": json.dumps(scope),
                    "rev-parse": "tree", "diff": diff}[cmd]
        diff = ".github/ci/release-gate.py"
        self.assertEqual(check(event, git, lambda _: response), 77)
        diff = "Dockerfile"
        with self.assertRaises(ValueError):
            check(event, git, lambda _: response)
        diff = ""
        response["jobs"].pop()
        with self.assertRaises(ValueError):
            check(event, git, lambda _: response)
        scope["candidateSHA"] = "c"*40
        self.assertIsNone(check(event, git, lambda _: response))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Ensure source inventory cannot hide replacements, corruption or path escapes."""
# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import sys
import unittest
import zipfile

# The source-input guard intentionally rejects ignored files in scripts/.
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("engine_inventory", ROOT/"scripts/engine-license-inventory.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class EngineInventory(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_replacement_metadata_and_local_sources_are_preserved(self):
        text = "\tdep\told.example/hcl\tv1.0.0\n\t=>\tnew.example/hcl\tv2.0.0\th1:verified\n"
        entry = inventory.build_modules(text)[0]
        self.assertEqual(entry["module"], "old.example/hcl")
        self.assertEqual(entry["replacement"]["module"], "new.example/hcl")
        local = {"module":"repo.example/backend", "version":"v0.0.0", "h1":None,
                 "replacement":{"module":"./internal/backend", "version":"(devel)", "h1":None}}
        result = inventory.collect(local, self.root, False)
        self.assertEqual(result["status"], "requires-exact-engine-source")

    def test_zip_corruption_and_unsafe_paths_are_rejected(self):
        archive = self.root/"module.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("example.test/module@v1.0.0/LICENSE", b"upstream terms")
        with self.assertRaises(ValueError):
            inventory.verified_zip(archive,"example.test/module","v1.0.0","h1:wrong")
        for name in ["example.test/module@v1.0.0/../LICENSE", "example.test/module@v1.0.0/..\\LICENSE",
                     "example.test/module@v1.0.0//LICENSE"]:
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr(name,b"bad")
            with self.subTest(name=name), self.assertRaises(ValueError):
                inventory.verified_zip(archive,"example.test/module","v1.0.0","h1:wrong")

    def test_local_module_is_bound_to_verified_engine_source(self):
        archive = self.root/"engine.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("engine/LICENSE", "upstream unchanged license")
            z.writestr("engine/internal/backend/go.mod", "module repo.example/backend\n")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        entry = {"module":"repo.example/backend", "sourceKind":"engine-source-archive", "sourcePath":"internal/backend"}
        result = inventory.source_archive(archive,digest,"a"*40,[entry])
        self.assertEqual(entry["status"], "verified-engine-source-path")
        self.assertEqual(result["licenseConcluded"], "NOASSERTION")
        with self.assertRaises(ValueError):
            inventory.source_archive(archive,"f"*64,"a"*40,[])
        with self.assertRaises(ValueError):
            inventory.source_archive(archive,digest,"a"*40,[entry|{"module":"wrong.example/backend"}])

    def test_source_archive_cannot_escape_notice_destination(self):
        archive = self.root/"engine.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("//outside/LICENSE", "must never escape")
        with self.assertRaises(ValueError):
            inventory.source_archive(archive,hashlib.sha256(archive.read_bytes()).hexdigest(),"a"*40,[],self.root/"notices")
        self.assertFalse((self.root/"notices").exists())

    def test_post_root_absolute_or_ambiguous_source_paths_are_rejected_before_write(self):
        archive = self.root/"engine.zip"
        outside = self.root/"outside"/"LICENSE"
        for name in ["engine/"+str(outside), "engine/sub//LICENSE", "engine/./LICENSE"]:
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("engine/LICENSE", "must not write even an earlier valid entry")
                z.writestr(name, "must not escape")
            with self.subTest(name=name), self.assertRaises(ValueError):
                inventory.source_archive(archive, hashlib.sha256(archive.read_bytes()).hexdigest(),
                                         "a"*40, [], self.root/"notices")
            self.assertFalse(outside.exists())
            self.assertFalse((self.root/"notices").exists())

    def test_notices_are_verbatim_and_missing_or_tampered_sets_fail(self):
        notices = self.root/"notices"
        notices.mkdir()
        body = b"upstream terms\r\nincluding original formatting\x00\n"
        (notices/"LICENSE").write_bytes(body)
        expected = {"LICENSE":hashlib.sha256(body).hexdigest()}
        result = inventory.notice_bundle(notices, self.root/"notices.txt", expected)
        self.assertEqual(result["verbatimFiles"], 1)
        self.assertIn(body, (self.root/"notices.txt").read_bytes())
        with self.assertRaises(FileExistsError):
            inventory.notice_bundle(notices, self.root/"notices.txt", expected)
        with self.assertRaises(ValueError):
            inventory.notice_bundle(notices, self.root/"missing.txt", {})
        (notices/"LICENSE").write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            inventory.notice_bundle(notices, self.root/"tampered.txt", expected)
        self.assertFalse((self.root/"tampered.txt").exists())

    def test_pinned_payloads_have_matching_inventory_and_verbatim_notices(self):
        observed = json.loads((ROOT/"licensing/native/observed-images.json").read_text())
        dockerfile = (ROOT/"Dockerfile").read_text()
        self.assertFalse(observed["releaseApproval"])
        self.assertCountEqual([(r["engine"], r["verifiedPlatform"]) for r in observed["engines"]],
                              [(e, "linux/" + a) for e in ("terraform", "opentofu") for a in ("amd64", "arm64")])
        for row in observed["engines"]:
            with self.subTest(engine=row["engine"]):
                self.assertIn("FROM "+row["observedImageReference"]+" AS "+row["engine"], dockerfile)
                data = (ROOT/row["inventory"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), row["inventorySHA256"])
                metadata = json.loads(data)
                self.assertEqual(metadata["platform"], row["verifiedPlatform"])
                self.assertEqual(metadata["binarySHA256"], row["binarySHA256"])
                self.assertEqual(metadata["errors"], [])
                self.assertEqual(metadata["unresolvedLocalModules"], [])
                self.assertFalse(metadata["releaseApproval"])
                notices = (ROOT/row["noticeBundle"]).read_bytes()
                self.assertEqual(hashlib.sha256(notices).hexdigest(), row["noticeBundleSHA256"])
                self.assertEqual(metadata["noticeBundle"]["sha256"], row["noticeBundleSHA256"])
                self.assertIn("COPY "+row["noticeBundle"]+" ", dockerfile)
                self.assertIn(metadata["goRuntime"]["licenseSHA256"].encode(), notices)
                self.assertIn(metadata["goRuntime"]["patentsSHA256"].encode(), notices)
                self.assertFalse(row["engineRebuildExecuted"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Negative source packaging and source-before-binary promotion checks, offline."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SOURCE = load(ROOT/".github/ci/release-source.py", "release_source")
LEGACY = load(ROOT/"tests/release/test_bundle_promotion.py", "release_legacy")


def make_archive(path, revision, version):
    with tarfile.open(path, "w:gz") as archive:
        for key, value in [("SOURCE_REVISION", revision), ("SOURCE_VERSION", version)]:
            data = (value+"\n").encode()
            member = tarfile.TarInfo("source/"+key)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


class SourceArchive(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(self.sandbox.cleanup)
        self.bundle = Path(self.sandbox.name)
        self.archive = self.bundle/"candidate_source.tar.gz"
        make_archive(self.archive, "a"*40, "v0.0.0")
        self.data = SOURCE.create(self.bundle, self.archive.name, "a"*40, "b"*40, "v0.0.0")
        self.manifest = self.bundle/"source-manifest.json"

    def test_valid_local_oci_has_the_exact_archive(self):
        self.assertEqual(SOURCE.check(self.bundle, self.manifest), self.data)

    def test_missing_tampered_archive_and_wrong_revision_are_rejected(self):
        original = self.archive.read_bytes()
        for content in [None, b"altered"]:
            with self.subTest(content=content):
                if content is None:
                    self.archive.unlink()
                else:
                    self.archive.write_bytes(content)
                with self.assertRaises(SOURCE.SourceBlocked):
                    SOURCE.check(self.bundle, self.manifest)
                self.archive.write_bytes(original)
        data = self.data | {"source_sha": "c"*40}
        self.manifest.write_text(json.dumps(data))
        with self.assertRaises(SOURCE.SourceBlocked):
            SOURCE.check(self.bundle, self.manifest)

    def test_path_escape_and_source_blob_tampering_are_rejected(self):
        self.manifest.write_text(json.dumps(self.data | {"source_archive": "../candidate_source.tar.gz"}))
        with self.assertRaises(SOURCE.SourceBlocked):
            SOURCE.check(self.bundle, self.manifest)
        self.manifest.write_text(json.dumps(self.data))
        blob = self.bundle/"source-oci/blobs/sha256"/self.data["source_archive_sha256"]
        blob.write_bytes(b"different blob")
        with self.assertRaises(SOURCE.SourceBlocked):
            SOURCE.check(self.bundle, self.manifest)

    def fake_public_read(self, wrong=False):
        def run(arguments, env=None):
            self.assertNotIn("GH_TOKEN", env)
            self.assertNotIn("GITHUB_TOKEN", env)
            config = Path(arguments[arguments.index("--registry-config")+1])
            self.assertEqual(json.loads(config.read_text()), {"auths": {}})
            if arguments[0] == "manifest":
                return types.SimpleNamespace(returncode=0, stdout=json.dumps({"digest": self.data["source_oci_digest"]}).encode())
            target = Path(arguments[arguments.index("--output")+1])
            target.mkdir()
            (target/self.archive.name).write_bytes(b"different source" if wrong else self.archive.read_bytes())
            return types.SimpleNamespace(returncode=0, stdout=b"")
        return run

    def test_anonymous_download_is_content_bound(self):
        with patch.object(SOURCE, "run_oras", side_effect=self.fake_public_read()):
            self.assertEqual(SOURCE.verify(self.manifest, "iacstack")["sha256"], self.data["source_archive_sha256"])
        with patch.object(SOURCE, "run_oras", side_effect=self.fake_public_read(wrong=True)):
            with self.assertRaises(SOURCE.SourceBlocked):
                SOURCE.verify(self.manifest, "iacstack")
        with patch.object(SOURCE, "run_oras", return_value=types.SimpleNamespace(returncode=1)):
            with self.assertRaises(SOURCE.SourceBlocked):
                SOURCE.verify(self.manifest, "iacstack")

    def test_source_copy_uses_destination_scoped_registry_config(self):
        config = str(self.bundle / "ephemeral-registry.json")
        calls = []
        def oras(arguments, env=None):
            calls.append(arguments)
            if arguments[:2] == ["manifest", "fetch"]:
                self.assertEqual(arguments[2:4], ["--registry-config", config])
                return types.SimpleNamespace(returncode=1, stderr=b"MANIFEST_UNKNOWN")
            # ORAS 1.2.3 rejects the unary flag on its binary-target cp command.
            if "--registry-config" in arguments:
                return types.SimpleNamespace(returncode=1, stderr=b"Error: unknown flag: --registry-config")
            self.assertEqual(arguments[0:2], ["cp", "--from-oci-layout"])
            self.assertEqual(arguments[3:5], ["--to-registry-config", config])
            self.assertEqual(arguments[-1], "ghcr.io/iacstack/iacstack-controller:source-v0.0.0")
            return types.SimpleNamespace(returncode=0)
        with patch.object(SOURCE, "run_oras", side_effect=oras):
            SOURCE.copy_source(self.bundle, self.data, "iacstack", ["--registry-config", config])
        self.assertEqual(2, len(calls))

    def test_existing_source_tag_cannot_be_replaced(self):
        mismatch = types.SimpleNamespace(returncode=0, stdout=json.dumps({"digest": "sha256:"+"f"*64}).encode())
        with patch.object(SOURCE.subprocess, "run"), patch.object(SOURCE, "run_oras", return_value=mismatch) as registry:
            with self.assertRaises(SOURCE.SourceBlocked):
                SOURCE.publish(self.bundle, self.manifest, "iacstack")
            self.assertEqual(registry.call_count, 1)

    def test_wrong_recorded_version_is_rejected(self):
        self.manifest.write_text(json.dumps(self.data | {"version": "v0.0.1"}))
        with self.assertRaises(SOURCE.SourceBlocked):
            SOURCE.check(self.bundle, self.manifest)

    def test_release_review_blocks_before_any_source_publication(self):
        with patch.object(SOURCE.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "review")), patch.object(SOURCE, "run_oras") as registry:
            with self.assertRaises(subprocess.CalledProcessError):
                SOURCE.publish(self.bundle, self.manifest, "iacstack")
            registry.assert_not_called()


@unittest.skipUnless(shutil.which("jq") and shutil.which("git"), "requires jq and Git")
class SourcePromotion(unittest.TestCase):
    def setUp(self):
        self.fixture = LEGACY.ReleaseBundleTest("test_check_and_promote_without_rebuild")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root, self.bundle = self.fixture.root, self.fixture.bundle
        ci = self.root/".github/ci"
        ci.mkdir(parents=True)
        for name in ["release-bundle.sh", "release-source.py"]:
            shutil.copyfile(ROOT/".github/ci"/name, ci/name)
        self.script = ci/"release-bundle.sh"
        (self.root/"scripts").mkdir()
        shutil.copyfile(ROOT/"scripts/release_profile.py", self.root/"scripts/release_profile.py")
        # Approval exists only in this isolated synthetic fixture, never the repo record.
        (self.root/"scripts/check-license.py").write_text("raise SystemExit(0)\n")
        (self.root/"licensing").mkdir()
        (self.root/"licensing/release-review.json").write_text("{}")
        self.archive = self.bundle/"candidate_source.tar.gz"
        make_archive(self.archive, self.fixture.source, self.fixture.version)
        meta = SOURCE.create(self.bundle, self.archive.name, self.fixture.source, self.fixture.tree, self.fixture.version)
        manifest = json.loads(self.fixture.manifest.read_text()) | meta
        self.fixture.manifest.write_text(json.dumps(manifest))
        self.fixture.env.update(ACCEPTED_MANIFEST_SHA256=hashlib.sha256(self.fixture.manifest.read_bytes()).hexdigest(),
                                MOCK_SOURCE_FILE=str(self.archive))
        self.fixture.mock("oras", '''#!/usr/bin/env python3
import json,os,sys,shutil
from pathlib import Path
args=sys.argv[1:]; root=Path(os.environ['RUNNER_TEMP']); statefile=root/'registry.json'
state=json.loads(statefile.read_text()) if statefile.exists() else {}
with (root/'trace.jsonl').open('a') as log:log.write(json.dumps(args)+'\\n')
if args[0]=='login':sys.stdin.read()
elif args[0]=='cp':
 state[args[-1]]=args[-2].split('@')[-1];statefile.write_text(json.dumps(state))
elif args[:2]==['manifest','fetch']:
 ref=args[-1]; digest=state.get(ref)
 if '@' in ref and ref.split('@')[-1] in state.values():digest=ref.split('@')[-1]
 if digest:print(json.dumps({'digest':digest}))
 else:print('MANIFEST_UNKNOWN',file=sys.stderr);sys.exit(1)
elif args[0]=='pull':
 if os.environ.get('FAIL_SOURCE_PUBLIC'):sys.exit(1)
 target=Path(args[args.index('--output')+1]);target.mkdir()
 source=Path(os.environ['MOCK_SOURCE_FILE']);shutil.copyfile(source,target/source.name)
else:sys.exit(2)
''')

    def invoke(self, **extra):
        return subprocess.run(["bash", str(self.script), "promote"], cwd=self.root,
                              env=self.fixture.env | extra, capture_output=True, text=True)

    def test_source_is_read_anonymously_before_any_non_source_copy(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        trace = [json.loads(line) for line in (self.root/"trace.jsonl").read_text().splitlines()]
        copies = [(i, args) for i, args in enumerate(trace) if args[0] == "cp"]
        download = next(i for i, args in enumerate(trace) if args[0] == "pull")
        self.assertEqual(len(copies), 5)
        self.assertIn(":source-", copies[0][1][-1])
        self.assertTrue(copies[0][0] < download < copies[1][0])
        promotion = json.loads((self.root/"promotion.json").read_text())
        self.assertEqual(promotion["corresponding_source"]["sha256"], SOURCE.sha(self.archive))
        self.assertEqual(self.invoke().returncode, 0)  # immutable matching retry

    def test_failed_anonymous_source_read_never_copies_images_or_chart(self):
        result = self.invoke(FAIL_SOURCE_PUBLIC="1")
        self.assertNotEqual(result.returncode, 0)
        refs = json.loads((self.root/"registry.json").read_text())
        self.assertEqual(len(refs), 1)
        self.assertIn(":source-", next(iter(refs)))
        self.assertFalse((self.root/"promotion.json").exists())

    def test_source_tampering_fails_before_any_registry_write(self):
        self.archive.write_bytes(b"tampered")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertFalse((self.root/"registry.json").exists())


if __name__ == "__main__":
    unittest.main()

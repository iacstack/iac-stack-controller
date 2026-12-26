# SPDX-License-Identifier: Apache-2.0
import runpy
import tempfile
import unittest
from pathlib import Path

release = runpy.run_path(str(Path(__file__).resolve().parents[2] / ".github/ci/hosted-080.py"))


class HostedRelease(unittest.TestCase):
    def test_dispatch_context(self):
        env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_WORKFLOW_REF=release["WORKFLOW"],
                   GITHUB_JOB="package", GITHUB_REF="refs/heads/main", VERSION="v0.8.0",
                   GITHUB_REPOSITORY="iacstack/iac-stack-controller")
        release["context"](env, "package")
        for key in env:
            with self.subTest(key=key), self.assertRaises(ValueError):
                release["context"]({**env, key: "other"}, "package")
        with self.assertRaises(ValueError):
            release["context"](env, "publish")

    def test_change_to_staged_content_blocks_publication(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            bundle = base / "bundle"
            bundle.mkdir()
            path = bundle / "image"
            path.write_bytes(b"one")
            g = release["gate"]
            digest = g["digest"](g["encode"](release["index"](bundle)))
            path.write_bytes(b"two")
            from unittest.mock import patch
            with patch.dict("os.environ", ACCEPTED=digest), self.assertRaisesRegex(ValueError, "Transport"):
                release["publish"](base, {"candidateSHA": "a" * 40})

    def test_immutable_names_in_instructions(self):
        notes = release["notes"]({"candidateSHA": "b" * 40},
            dict(digests={"chart": "one", "controller": "two"}, source_oci_digest="three",
                 source_archive_sha256="four"))
        self.assertIn("charts/iacstack-controller:0.8.0", notes)
        self.assertIn("iacstack-controller:v0.8.0", notes)
        self.assertNotIn(":latest", notes)


if __name__ == "__main__":
    unittest.main()

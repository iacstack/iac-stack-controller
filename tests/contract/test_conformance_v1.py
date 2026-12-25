import hashlib
import json
import unittest
from pathlib import Path


class Manifest(unittest.TestCase):
    def test_bundle(self):
        root = Path(__file__).parent / "conformance/v1"
        manifest = json.loads((root / "manifest.json").read_bytes())
        self.assertEqual(manifest["schema"], "iacstack-conformance/v1")
        files = {"manifest.json", "manifest.schema.json"}
        self.assertEqual({v["case"] for v in manifest["cases"]}, {f"C{i:02}" for i in range(1, 31)})
        for case in manifest["cases"]:
            for key in ("input", "expected"):
                path = case[key]
                self.assertNotIn(path, files)
                files.add(path)
                self.assertEqual(hashlib.sha256((root / path).read_bytes()).hexdigest(), case[key + "SHA256"])
                json.loads((root / path).read_bytes())
        self.assertEqual(files, {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()})

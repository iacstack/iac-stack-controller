# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import unittest
import verify as v


class RunnerScope(unittest.TestCase):
    def test_separate_version(self):
        for name in v.TARGETS:
            self.assertEqual(v.identity(name, v.TAG), "iacstack-" + name + ":runner-v0.1.0")
            for tag in ("latest", "v0.8.5", "runner-v01.0.0", "runner-v1.0.0-rc.1", "source-" + v.TAG):
                with self.assertRaises(ValueError):
                    v.identity(name, tag)
        for name in ("controller", "chart", "runner-other"):
            with self.assertRaises(ValueError):
                v.identity(name, v.TAG)

    def test_source_inputs(self):
        for target in v.TARGETS:
            rows = v.source_scope(target)
            self.assertTrue(rows)
            self.assertTrue(all(target in r["targets"] for r in rows))
            self.assertTrue(any(r.get("kind") == "debian-source-file" for r in rows))
            self.assertTrue(any(r.get("kind") != "debian-source-file" for r in rows))

    def test_stable_contract(self):
        base = Path("baseline")
        for folder in ("api", "cmd", "config/crd", "internal"):
            def files(root):
                return {p.relative_to(root) for p in (root / folder).rglob("*") if p.is_file()}
            self.assertEqual(files(base), files(Path(".")))
            for path in files(base):
                old = (base / path).read_bytes()
                if path.as_posix() == "internal/cli/generator/catalog.go":
                    old = old.replace(b'"terraform": "1.17.2", "opentofu": "1.13.11"',
                                      b'"terraform": "1.17.3", "opentofu": "1.13.13"')
                self.assertTrue(old == path.read_bytes(), str(path))
        for name in ("go.mod", "go.sum"):
            self.assertEqual((base / name).read_bytes(), Path(name).read_bytes())


if __name__ == "__main__":
    unittest.main()

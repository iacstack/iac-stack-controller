#!/usr/bin/env python3
"""Exercise the real deny-by-default Docker context without starting containers."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
NOTICES = ["opentofu-1.13.11-linux-amd64-NOTICES.txt",
           "terraform-1.17.2-linux-amd64-NOTICES.txt"]


class DockerLegalContext(unittest.TestCase):
    def test_engine_allowlist_is_exact(self):
        allowed = [line for line in (ROOT/".dockerignore").read_text().splitlines()
                   if line.startswith("!licensing/engines/")]
        self.assertEqual(set(allowed), {"!licensing/engines/"} |
                         {"!licensing/engines/"+name for name in NOTICES})

    def build(self, source):
        if not shutil.which("docker"):
            self.skipTest("Docker/BuildKit is required for the real context check")
        temporary = tempfile.TemporaryDirectory(prefix="iacstack-legal-context-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        dockerfile = root/"Dockerfile"
        dockerfile.write_text("FROM scratch\n"+source)
        output = root/"output"
        result = subprocess.run(["docker", "buildx", "build", "--progress=plain",
                                 "--file", str(dockerfile), "--output", "type=local,dest="+str(output),
                                 str(ROOT)], text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=120)
        return result, output

    def test_kubectl_reaches_actual_build_context_verbatim(self):
        name = "licensing/native/kubectl-NOTICES.txt"
        result, output = self.build("COPY " + name + " /notices.txt\nCOPY scripts/build-kubectl.sh /build.sh\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual((output / "build.sh").read_bytes(), (ROOT / "scripts/build-kubectl.sh").read_bytes())
        self.assertEqual((output / "notices.txt").read_bytes(), (ROOT / name).read_bytes())

    def test_engine_notices_reach_actual_build_context_verbatim(self):
        source = "".join("COPY licensing/engines/"+name+" /"+name+"\n" for name in NOTICES)
        result, output = self.build(source)
        self.assertEqual(result.returncode, 0, result.stdout)
        for name in NOTICES:
            self.assertEqual((output/name).read_bytes(), (ROOT/"licensing/engines"/name).read_bytes())

    def test_existing_engine_inventory_remains_outside_actual_context(self):
        name = "licensing/engines/observed-images.json"
        self.assertTrue((ROOT/name).is_file())
        result, _ = self.build("COPY "+name+" /inventory.json\n")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("not found", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()

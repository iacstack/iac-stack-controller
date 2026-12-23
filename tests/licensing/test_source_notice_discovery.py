#!/usr/bin/env python3
"""A real source tar keeps legal Go files without adding compilable packages."""
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SourceNoticeDiscovery(unittest.TestCase):
    def test_packaged_notice_go_file_is_preserved_but_not_compiled(self):
        if not shutil.which("go"):
            self.skipTest("A local Go toolchain is required for source-archive discovery")
        with tempfile.TemporaryDirectory(prefix="iacstack-source-notices-") as temporary:
            temp = Path(temporary)
            fixture = temp/"repo"
            fixture.mkdir()
            env = os.environ.copy()
            env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                       GOPROXY="off", GOTOOLCHAIN="local", GOWORK="off", CGO_ENABLED="0",
                       GOMAXPROCS="1", GOMEMLIMIT="512MiB")

            def command(arguments, cwd=fixture, success=True):
                result = subprocess.run(arguments, cwd=cwd, env=env, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
                if success:
                    self.assertEqual(result.returncode, 0, result.stdout)
                return result

            for name in ["scripts/package-corresponding-source.sh", "scripts/check-source-inputs.py"]:
                target = fixture/name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT/name, target)
            (fixture/"go.mod").write_text("module example.invalid/iac-stack-controller\n\ngo 1.26.12\n")
            (fixture/"go.sum").write_text("")
            for name in ["cmd/main.go", "cmd/iacstack/main.go"]:
                target = fixture/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("package main\nfunc main() {}\n")
            notice = "package spec\nimport \"testing\"\nfunc TestLicense(t *testing.T) { missingUpstreamHelper(t) }\n"
            collector = ('#!/usr/bin/env bash\nset -euo pipefail\n'
                         'mkdir -p "$1/third-party/example.invalid/upstream"\n'
                         ': > "$1/go-modules.tsv"\n'
                         'cat > "$1/third-party/example.invalid/upstream/license_test.go" <<\'GO\'\n'
                         + notice + 'GO\n')
            (fixture/"scripts/collect-licenses.sh").write_text(collector)
            command(["git", "init", "--quiet"])
            command(["git", "add", "."])
            command(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "-c", "core.hooksPath=/dev/null", "commit", "--quiet", "-m", "source fixture"])
            command(["bash", "scripts/package-corresponding-source.sh", str(temp/"output"), "v0.0.0"])
            archive = next((temp/"output").glob("*_source.tar.gz"))
            prefix = "source/_corresponding-source-legal/"
            with tarfile.open(archive) as source:
                stored = source.extractfile(prefix+"third-party/example.invalid/upstream/license_test.go").read()
                self.assertEqual(stored, notice.encode())
                self.assertIn(prefix.removeprefix("source/"), source.extractfile("source/SOURCE_BUILD_NOTES").read().decode())
                source.extractall(temp/"extracted", filter="data")
            extracted = temp/"extracted/source"
            packages = command(["go", "list", "./..."], cwd=extracted).stdout.splitlines()
            self.assertEqual(packages, ["example.invalid/iac-stack-controller/cmd",
                                        "example.invalid/iac-stack-controller/cmd/iacstack"])
            command(["go", "build", "-mod=vendor", "-o", str(temp/"manager"), "./cmd"], cwd=extracted)
            command(["go", "test", "./..."], cwd=extracted)
            # Reproduce the old layout in this extraction only, without editing
            # or excluding any notice. The source tar itself remains unchanged.
            (extracted/"_corresponding-source-legal").rename(extracted/"corresponding-source-legal")
            failed = command(["go", "test", "./..."], cwd=extracted, success=False)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("undefined: missingUpstreamHelper", failed.stdout)
            self.assertEqual((extracted/"corresponding-source-legal/third-party/example.invalid/upstream/license_test.go").read_bytes(), stored)


if __name__ == "__main__":
    unittest.main()

"""Offline contracts for the Backstage lab. No GitHub account or cluster required."""
import hashlib
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "examples/backstage-kind"
SAMPLES = ROOT / "website/static/examples"
GUIDE = ROOT / "website/content/docs/getting-started"
prepare = runpy.run_path(str(LAB / "catalog.py"))["prepare"]


class BackstageKind(unittest.TestCase):
    def test_both_aliases_match_the_standalone_quickstarts(self):
        for engine in ("argo", "tekton"):
            with self.subTest(engine=engine):
                tf = SAMPLES / "terraform-nginx"
                if engine == "tekton":
                    tf /= engine
                ansible = SAMPLES / "ansible-kind" / engine
                merged = yaml.safe_load((LAB / engine / "values.yaml").read_text())
                aliases = [yaml.safe_load((folder / "values.yaml").read_text())["workflows"][0]
                           for folder in (tf, ansible)]
                self.assertEqual(merged["workflows"], aliases)
                self.assertIn(merged["defaultWorkflow"], {a["name"] for a in aliases})
                self.assertTrue(merged["controller"]["watchAllNamespaces"])

    def test_catalog_pins_exact_git_files_and_matching_offerings(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "lab"
            prepare("example/kind-catalog", folder)
            repo = folder / "catalog"

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo)

            config = yaml.safe_load((folder / "registry.yaml").read_bytes())
            catalog, = config["iacstack"]["catalogs"]
            self.assertEqual(catalog["grants"], [
                {"subject": "user:default/squad", "mode": "consume", "destinations": ["kind"]}])
            self.assertEqual(catalog["destinations"][0]["namespace"], "iacstack-quickstart")
            registry = catalog["registry"]
            self.assertEqual(len(registry["entries"]), 6)
            expected = {"terraform-nginx", "terraform-http-echo", "ansible-nginx"}
            offerings = {}
            paths = {}
            for entry in registry["entries"]:
                is_module = entry["kind"] == "Offering"
                key = entry["id"]
                directory = "offerings" if is_module else "blueprints"
                raw = git("show", f"{entry['commit']}:{directory}/{key}/{entry['version']}.yaml")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["digest"])
                doc = yaml.safe_load(raw)
                self.assertEqual(doc["kind"], entry["kind"])
                self.assertEqual(doc["id"], key)
                if is_module:
                    offerings[key] = {k: entry[k] for k in ("kind", "id", "version", "digest")}
                    source = doc["source"]
                    self.assertIn(source, registry["bindings"])
                    self.assertEqual(source["workflow"], key.split("-")[0] + "-manual")
                    self.assertEqual(source["repository"], "https://github.com/example/kind-catalog")
                    self.assertEqual(source["path"], "modules/" + key)
                    self.assertEqual(source["revision"], git("rev-parse", "main^").decode().strip())
                    files = git("ls-tree", "--name-only", source["revision"] + ":" + source["path"])
                    self.assertTrue(files)
                    for filename in files.decode().splitlines():
                        self.assertEqual(git("show", f"{source['revision']}:{source['path']}/{filename}"),
                                         (ROOT / "examples" / key / filename).read_bytes())
                else:
                    node, = doc["stacks"]
                    self.assertEqual(node["name"], "stack")
                    self.assertEqual(entry["requires"], [node["offering"]])
                    paths[key] = node["offering"]
            self.assertEqual(set(paths), expected)
            self.assertEqual(paths, offerings)
            self.assertEqual(git("status", "--porcelain"), b"")
            with self.assertRaises(FileExistsError):
                prepare("example/kind-catalog", folder)
            with self.assertRaises(SystemExit):
                prepare("https://github.com/example/other", Path(tmp) / "other")

    def test_localized_commands_and_engine_selectors(self):
        commands = []
        for locale in ("", ".pt-br"):
            page = (GUIDE / f"backstage-kind{locale}.md").read_text()
            self.assertEqual(page.count("{{< engine-tabs >}}"), 1)
            for engine in ("argo", "tekton"):
                parts = re.findall('{{< engine-part "' + engine + '" >}}(.*?){{< engine-part "end" >}}',
                                   page, re.DOTALL)
                self.assertIn("install-092.sh " + engine, parts[0])
                self.assertIn(f"namespaces/{engine}/services/ansible-web", parts[1])
            blocks = re.findall(r"```bash\n(.*?)\n```", page, re.DOTALL)
            commands.append([block.replace("seu-usuario/", "github-owner/") for block in blocks])
            for block in blocks:
                subprocess.run(["bash", "-n"], input=block, text=True, check=True)
        self.assertEqual(commands[0], commands[1])
        for script in LAB.glob("*.sh"):
            subprocess.run(["bash", "-n", str(script)], check=True)

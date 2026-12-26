import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

from runner import RECIPES, inspect, request, digest

ROOT = Path(__file__).resolve().parent


class Kit(unittest.TestCase):
    def test_pins(self):
        for src, pin in json.loads((ROOT/"sources.json").read_bytes()).items():
            self.assertEqual(hashlib.sha256((ROOT.parents[1]/src).read_bytes()).hexdigest(), pin, src)

    def test_recipes(self):
        for recipe, (_, target, desired, scope) in RECIPES.items():
            for engine in ("argo", "tekton"):
                with self.subTest(recipe=recipe, engine=engine):
                    msg = request(recipe)
                    uid = "lab-" + engine
                    def read(s, t):
                        self.assertEqual((s, t), (scope, target))
                        return desired
                    result = inspect(recipe, engine, msg, uid, read)
                    self.assertEqual(result.get("decision") or result["execution-result"]["outcome"], "NoChanges")
                    with self.assertRaisesRegex(ValueError, "PostconditionMissing"):
                        inspect(recipe, engine, msg, uid, lambda *_: None)
                    for field in ("binding", "pinnedReference", "workflow", "intentHash"):
                        with self.assertRaisesRegex(ValueError, "RequestMismatch"):
                            inspect(recipe, engine, dict(msg, **{field: "changed"}), uid, read)

    @unittest.skipUnless(shutil.which("iacstack"), "build the CLI and add it to PATH")
    def test_cli(self):
        for recipe in RECIPES:
            message = request(recipe)
            env = dict(os.environ, INTENT=json.dumps(message), WORKFLOW=message["workflow"])
            got = subprocess.check_output(["iacstack", "intent", "read"], env=env)
            self.assertEqual(digest(json.loads(got)), digest(message))
        for engine in ("argo", "tekton"):
            path = ROOT.parents[1] / "typed-inputs" / (engine + ".yaml")
            for op in ("validate", "test"):
                got = json.loads(subprocess.check_output(["iacstack", "contract", op, path,
                                                          "--output", "json"]))
                self.assertEqual((got["engine"], got["effect"]), (engine, "none"))

    def test_local_plans(self):
        module = ROOT.parents[1] / "typed-inputs"
        revision = hashlib.sha256((module/"main.tf").read_bytes()).hexdigest()
        self.assertEqual(revision, "573cfda87fc2a763c003af674984959945eb4ebb9d7faa5dec3ab1e1fb9f06ca")
        for binary in ("terraform", "tofu"):
            with self.subTest(binary=binary), tempfile.TemporaryDirectory() as directory:
                if not shutil.which(binary):
                    self.skipTest(binary + " unavailable")
                shutil.copyfile(module/"main.tf", Path(directory)/"main.tf")
                env = dict(PATH=os.environ["PATH"], CHECKPOINT_DISABLE="1", HOME=directory,
                           TF_IN_AUTOMATION="true")
                def run(*args):
                    return subprocess.check_output([binary, *args], cwd=directory, env=env, timeout=30)
                run("init", "-backend=false", "-input=false")
                inputs = dict(label="007", enabled=False, replicas=0, tags={"id":"false"},
                              settings=dict(options=[], active=False))
                (Path(directory)/"local.tfvars.json").write_text(json.dumps(inputs))
                run("plan", "-input=false", "-refresh=false", "-detailed-exitcode",
                    "-var-file=local.tfvars.json", "-out=plan.bin")
                result = json.loads(run("show", "-json", "plan.bin"))
                self.assertFalse(result.get("resource_changes"))
                self.assertEqual([c["status"] for c in result["checks"]], ["pass"])
                self.assertEqual(digest(inputs), digest({k:v["value"] for k,v in result["variables"].items()}))

    def test_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            def run(arg):
                return subprocess.check_output(["sh", ROOT/"shell.sh", arg], cwd=directory).strip()
            self.assertEqual(run("configure"), b"changed")
            self.assertEqual(run("inspect"), b"enabled")
            self.assertEqual(run("configure"), b"unchanged")
            self.assertEqual((Path(directory)/"setting").read_bytes().strip(), b"enabled")

    @unittest.skipUnless(shutil.which("ansible-playbook"), "ansible-core not installed")
    def test_ansible(self):
        with tempfile.TemporaryDirectory() as directory:
            shutil.copyfile(ROOT/"agent.yaml", Path(directory)/"agent.yaml")
            for count in (1, 0):
                out = subprocess.check_output(["ansible-playbook", "-i", "localhost,", "agent.yaml"],
                                              cwd=directory, env=dict(os.environ, ANSIBLE_NOCOLOR="1"))
                self.assertIn(("changed=" + str(count)).encode(), out)
                self.assertEqual((Path(directory)/"marker").read_bytes(), b"healthy")

    def test_exclusive_writer_model(self):
        for resource in ("state", "vm"):
            lock, ready = threading.Lock(), threading.Barrier(2, timeout=5)
            owners, effects = {}, []
            def contend(namespace):
                ready.wait()
                with lock:
                    if resource in owners:
                        return False
                    owners[resource] = (namespace, 1)
                    return True
            def effect(lease):
                with lock:
                    if owners.get(resource) != lease:
                        raise ValueError("LeaseLost")
                    effects.append(lease)
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                self.assertEqual(sum(pool.map(contend, ("one", "two"))), 1)
            expired = owners[resource]
            owners[resource] = ("recovery", 2)
            with self.assertRaisesRegex(ValueError, "LeaseLost"):
                effect(expired)
            effect(owners[resource])
            self.assertEqual(effects, [("recovery", 2)])

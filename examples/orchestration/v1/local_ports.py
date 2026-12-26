"""Installation-owned local fixtures. All processes run in a disposable directory."""
from dataclasses import replace
import os
import json
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess

from governed import fingerprint, require

ROOT = Path(__file__).resolve().parent


class Sandbox:
    def __init__(self, work, reg, validate_fence):
        self.root = Path(work).resolve()
        require(not any(self.root.iterdir()), "NonEmptyLab")
        self.reg, self.validate_fence = reg, validate_fence
        self.tool = {"terraform": "terraform", "opentofu": "tofu"}.get(reg.recipe)
        require(self.tool or reg.recipe in ("ansible", "shell", "custom"), "Recipe")
        if self.tool:
            # Built-in resource. No provider installation, module sources or remote backend.
            (self.root/"main.tf").write_text('resource "terraform_data" "lab" { input = "clean" }\n')
            self.invoke(self.tool, "init", "-input=false", "-backend=false")
        if reg.recipe == "ansible":
            shutil.copyfile(ROOT/"agent.yaml", self.root/"agent.yaml")
        if reg.recipe == "shell":
            shutil.copyfile(ROOT/"shell.sh", self.root/"shell.sh")

    def invoke(self, *args):
        env = dict(PATH=os.environ["PATH"], HOME=str(self.root), CHECKPOINT_DISABLE="1",
                   TF_IN_AUTOMATION="true", ANSIBLE_NOCOLOR="1")
        if self.reg.recipe == "ansible" and "PYTHONPATH" in os.environ:
            env["PYTHONPATH"] = os.environ["PYTHONPATH"]
        return subprocess.run(args, env=env, stdin=subprocess.DEVNULL, cwd=self.root, timeout=90,
                              capture_output=True, check=True).stdout

    def retire(self):
        require(self.tool and self.read(self.reg) == "clean", "NoLabResource")
        self.reg = replace(self.reg, action="retire-lab", expected="absent")
        return self.reg

    def read(self, reg):
        require(self.reg == reg, "RegistrationChanged")
        if self.tool:
            if not (self.root/"terraform.tfstate").exists():
                return "absent"
            data = json.loads(self.invoke(self.tool, "show", "-json"))
            resources = data.get("values",{}).get("root_module",{}).get("resources",[])
            if not resources and reg.action == "retire-lab":
                state = json.loads((self.root/"terraform.tfstate").read_bytes())
                require(state["resources"] == [], "State")
                return "absent"
            require(len(resources) == 1 and resources[0]["address"] == "terraform_data.lab", "State")
            return resources[0]["values"]["output"]
        path = self.root/{"shell":"setting", "ansible":"marker", "custom":"active"}[reg.recipe]
        return path.read_text().strip() if path.exists() else "absent"

    def artifact(self, reg):
        if self.tool:
            return fingerprint([sha256((self.root/name).read_bytes()).hexdigest()
                                for name in ("main.tf", "reviewed.plan")])
        if reg.recipe == "custom":
            return fingerprint(["rotate", reg.version, reg.target])
        return sha256((self.root/("shell.sh" if reg.recipe == "shell" else "agent.yaml")).read_bytes()).hexdigest()

    def prepare(self, reg):
        if self.tool:
            retiring = reg.action == "retire-lab"
            flags = ["-destroy"] if retiring else []
            self.invoke(self.tool, "plan", "-input=false", "-refresh=false", "-out=reviewed.plan", *flags)
            doc = json.loads(self.invoke(self.tool, "show", "-json", "reviewed.plan"))
            require([(x["address"], x["change"]["actions"]) for x in doc["resource_changes"]]
                    == [("terraform_data.lab", ["delete" if retiring else "create"])], "UnexpectedPlan")
        return self.artifact(reg)

    def matches(self, reg, artifact):
        return self.reg == reg and artifact == self.artifact(reg)

    def apply(self, reg, artifact, fence):
        require(self.matches(reg, artifact) and self.validate_fence(reg, artifact, fence), "LeaseLost")
        if self.tool:
            self.invoke(self.tool, "apply", "-input=false", "reviewed.plan")
            flags = ["-destroy"] if reg.action == "retire-lab" else []
            self.invoke(self.tool, "plan", "-input=false", "-detailed-exitcode", *flags)
        elif reg.recipe == "shell":
            self.invoke("sh", "shell.sh", "configure")
            require(self.invoke("sh", "shell.sh", "inspect").strip() == b"enabled", "Inspection")
        elif reg.recipe == "ansible":
            self.invoke("ansible-playbook", "-i", "localhost,", "agent.yaml")
        else:
            (self.root/"active").write_text("version-2")

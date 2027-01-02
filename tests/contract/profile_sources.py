"""Follow the Argo Git artifact to the reviewed script for static contract checks."""
from pathlib import Path
import re
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[2]


def profile_script(template):
    container = template["container"]
    command, = container["command"]
    args = container["args"]
    if len(args) == 3:
        launcher, tool, path = args
        assert launcher == "/opt/kit/examples/quickstart-runtime/run.sh"
        assert tool == ("terraform" if "/eks-lab/" in path else "tofu")
    else:
        path, = args
    assert command in {"bash", "sh", "python3"}
    kit, = [a for a in template["inputs"]["artifacts"] if a["name"] == "reference-kit"]
    assert kit["git"]["repo"] == "https://github.com/iacstack/iac-stack-controller.git"
    assert re.fullmatch("[a-f0-9]{40}", kit["git"]["revision"])
    assert path.startswith(kit["path"] + "/scripts/profiles/")
    local = (ROOT / Path(path).relative_to(kit["path"])).resolve()
    assert local.is_relative_to(ROOT / "scripts/profiles")
    if command != "python3":
        subprocess.run([command, "-n", str(local)], check=True)
    return local.read_text(encoding="utf-8")


def profile_sources(path):
    text = path.read_text(encoding="utf-8")
    for obj in yaml.safe_load_all(text):
        if obj["kind"] == "WorkflowTemplate":
            for step in obj["spec"]["templates"]:
                if step.get("container", {}).get("command") == ["bash"]:
                    text += "\n" + profile_script(step)
    return text


# The public guides target the published tag independently of the development chart.
PUBLISHED = "v0.8.5"

"""Run the repository's Ansible PVC example with this commit and a private Kind image."""
import os
from pathlib import Path

import yaml

import lab as l
from rfc_kind import NS, EXEC, apply, cli, command, install, k, get, pending


def exercise(cfg):
    driver = os.environ["DRIVER"]
    sha = os.environ["CANDIDATE"]
    folder = Path("website/static/examples/ansible-kind")
    base = "parity-runner:" + l.LAB + "-baseansible"
    image = "parity-runner:" + l.LAB + "-ansible"
    command("docker", "build", "--target", "runner-ansible", "-t", base, ".")
    command("docker", "build", "-f", "-", "-t", image, ".", data=f"""
FROM {base}
RUN python3 /usr/share/iacstack/runtime.py prepare ansible /tmp/toolchain
ENV PATH="/tmp/toolchain/payload/bin:${{PATH}}"
RUN python3 /usr/share/iacstack/runtime.py verify ansible /tmp/toolchain
""")
    command("kind", "load", "docker-image", image, "--name", l.LAB)
    manifest = folder / driver
    stack = yaml.safe_load((folder / "stack.yaml").read_text())
    stack["apiVersion"] = "iacstack.io/v1beta1"
    pin = stack["spec"]["sourceRef"]["version"]
    stack["metadata"]["namespace"] = NS
    stack["spec"]["sourceRef"]["version"] = sha
    stack["spec"].pop("reconciliation")
    name = stack["metadata"]["name"]

    def render(file):
        text = (manifest / file).read_text().replace("namespace: " + driver, "namespace: " + EXEC)
        return text.replace(driver + "/ansible-site", EXEC + "/ansible-site").replace(
            "iacstack-ansible-runner:0.8.5", image).replace(pin, sha)

    apply(*yaml.safe_load_all(render("resources.yaml")))
    k("-n", EXEC, "rollout", "status", "deployment/ansible-web", "--timeout=150s")
    template = yaml.safe_load(render("workflow.yaml"))
    alias = yaml.safe_load(render("values.yaml"))["workflows"][0]
    if driver == "argo":
        template["spec"]["artifactRepositoryRef"] = dict(configMap="bench-artifacts", key="s3")
        apply(template)
    else:
        alias["pipelineRef"] = l.register_pipeline(template)["pipelineRef"]
    cfg["workflows"].append(alias)
    install(cfg)
    apply(stack)
    gate = pending(name)
    assert gate["approval"]["preview"]["workflowUID"] == gate["workflowUID"]
    cli("approve", name, "--plan-id", gate["approval"]["planID"])
    done = l.done(name)
    assert done["workflowUID"] == gate["workflowUID"] and done["resolvedSource"] == dict(
        reference=sha, binding="pvc:" + EXEC + "/ansible-site")
    native = get("workflow" if driver == "argo" else "pipelinerun", done["workflow"], EXEC)
    assert native["metadata"]["uid"] == done["workflowUID"]
    if driver == "tekton":
        children = native["status"]["childReferences"]
        assert {x["kind"] for x in children} == {"TaskRun", "CustomRun"}
        for child in children:
            obj = get(child["kind"].lower(), child["name"], EXEC)
            print("ansible", child["kind"], obj["metadata"]["uid"])
    result = k("-n", EXEC, "exec", "deployment/ansible-web", "--", "wget", "-qO-", "http://127.0.0.1/").stdout
    assert result.strip() == "<h1>Hello from Ansible</h1>"
    print("PASS ansible approval pvc http", done["workflowUID"], sha)

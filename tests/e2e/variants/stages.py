"""Lose a live Ansible execution pod immediately after an accepted claim."""
import os
from hashlib import sha256
import live as v
from pathlib import Path

import yaml

import lab as l
from rfc_kind import NS, EXEC, apply, cli, command, install, k, get, pending


def exercise(cfg):
    v.features(cfg)
    driver = os.environ["DRIVER"]
    sha = os.environ["CANDIDATE"]
    folder = Path("website/static/examples/ansible-kind")
    base = "parity-runner:" + l.LAB + "-baseansible"
    image = "parity-runner:" + l.LAB + "-ansible"
    command("docker", "build", "--target", "runner-ansible", "-t", base, ".")
    command("docker", "build", "-f", "-", "-t", image, ".", data=fr"""
FROM {base}
RUN python3 /usr/share/iacstack/runtime.py prepare ansible /tmp/toolchain
ENV PATH="/tmp/toolchain/payload/bin:${{PATH}}"
RUN python3 /usr/share/iacstack/runtime.py verify ansible /tmp/toolchain
RUN mkdir /tmp/barrier && printf '%s\n' '#!/bin/bash' 'set -eu' '/usr/local/bin/iacstack "$@"' \
    'if [[ "$1 ${{2:-}}" == "authorization claim" ]]; then touch /tmp/claimed; sleep 240; exit 19; fi' \
    >/tmp/barrier/iacstack && chmod +x /tmp/barrier/iacstack
ENV PATH="/tmp/barrier:${{PATH}}"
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

    def target():
        return k("-n", EXEC, "exec", "deployment/ansible-web", "--", "sh", "-ec",
                 "cd /usr/share/nginx/html && if test -f index.html; then sha256sum index.html; else echo missing; fi").stdout

    before = target()
    uid = gate["workflowUID"]
    assert gate["approval"]["preview"]["workflowUID"] == uid
    cli("approve", name, "--plan-id", gate["approval"]["planID"])
    assert l.ready_claim(name) == uid
    native = get(v.b.native(), gate["workflow"], EXEC)
    assert native["metadata"]["uid"] == uid
    assert l.run(name)["resolvedSource"] == dict(reference=sha, binding="pvc:" + EXEC + "/ansible-site")
    if not v.ARGO:
        for ref in native["status"]["childReferences"]:
            child = get(ref["kind"].lower(), ref["name"], EXEC)
            print("role", ref["pipelineTaskName"], ref["kind"], child["metadata"]["uid"])
    print("accepted", uid, sha, sha256(Path("licensing/native/ansible.lock").read_bytes()).hexdigest(),
          sha256(Path("scripts/ansible/apply.sh").read_bytes()).hexdigest())

    def barrier():
        for pod in get("pods", namespace=EXEC)["items"]:
            if pod["status"]["phase"] != "Running":
                continue
            for cont in pod["spec"]["containers"]:
                if cont["image"].endswith("-ansible"):
                    p = pod["metadata"]
                    if k("-n", EXEC, "exec", p["name"], "-c", cont["name"], "--", "test", "-f", "/tmp/claimed",
                         fail=False).returncode == 0:
                        return p

    active = l.wait(barrier, 80)
    assert before == target()
    print("cut after claim", active["uid"], uid)
    k("-n", EXEC, "delete", "pod", active["name"], "--grace-period=1", "--timeout=90s")
    closed = l.done(name, expect=None, timeout=300)
    assert closed["sequence"] == 1 and closed["workflowUID"] == uid
    assert closed["reason"] != "Verified" and closed.get("retryEligible") is not True
    if closed["closure"] == "Unknown":
        assert not closed.get("finishedAt")
    cli("retry", name, "--execution-uid", uid, reject=True)
    v.replace_leader()
    assert l.ready_claim(name) == uid and l.run(name)["workflowUID"] == uid
    assert before == target()
    print("PASS post-claim loss", uid, closed["closure"], closed["reason"])

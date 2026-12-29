#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run trusted local projects. Publish event metadata separately from review evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import ansible_runner
import yaml


def emit(phase, event, **fields):
    print(json.dumps({"source": "ansible-runner", "phase": phase, "event": event, **fields}), flush=True)


def prepare(project, deps):
    """Install only explicitly declared dependencies, once per attempt."""
    deps.mkdir(mode=0o700)
    for item in ("python", "collections", "roles"):
        (deps / item).mkdir()
    commands = []
    if (project / "requirements.txt").is_file():
        commands.append(("python", [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                                    "--no-compile", "--target", str(deps / "python"), "-r", "requirements.txt"]))
    galaxy = project / "requirements.yml"
    if galaxy.is_file():
        requirements = yaml.safe_load(galaxy.read_text())
        if not isinstance(requirements, dict) or requirements.keys() - {"collections", "roles"}:
            raise ValueError("expected a Galaxy requirements mapping")
        for kind in ("collection", "role"):
            folder = kind + "s"
            if requirements.get(folder):
                commands.append((folder, ["ansible-galaxy", kind, "install", "-r", galaxy.name,
                                          "-p", str(deps / folder)]))
    for kind, command in commands:
        emit("prepare", "install", kind=kind)
        subprocess.run(command, cwd=project, check=True, timeout=300, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    emit("prepare", "ready", groups=len(commands))


def fingerprint(deps):
    if not deps.is_dir() or deps.is_symlink():
        raise ValueError("invalid dependency directory")
    digest = hashlib.sha256()
    for path in sorted(deps.rglob("*")):
        if path.is_symlink():
            raise ValueError("unsupported dependency link")
        if path.is_file():
            digest.update(os.fsencode(path.relative_to(deps)) + b"\0")
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def run(phase, project, deps):
    # The event payload, module arguments and rendered task names may contain private values.
    def on_event(event):
        name = event.get("event")
        if name in {"runner_on_ok", "runner_on_failed", "runner_on_unreachable", "runner_on_skipped"}:
            changed = event.get("event_data", {}).get("res", {}).get("changed") is True
            emit(phase, name, counter=event["counter"], changed=changed)
        return False  # No raw job_events files are needed.

    def search_path(name, folder, defaults):
        return os.pathsep.join((str(deps / folder), os.getenv(name) or defaults))

    args = {"syntax": "--syntax-check", "apply": ""}.get(phase, "--check")
    if args == "--check":
        Path("/tmp/review.json").unlink(missing_ok=True)
    started = time.monotonic()
    with TemporaryDirectory(prefix="iacstack-ansible-") as private:
        result = ansible_runner.run(
            private_data_dir=private, project_dir=str(project), inventory="localhost,",
            playbook="playbook.yml", extravars=json.loads(Path("/tmp/vars.json").read_text()),
            envvars={
                "ANSIBLE_ROLES_PATH": search_path("ANSIBLE_ROLES_PATH", "roles",
                                                  "~/.ansible/roles:/usr/share/ansible/roles:/etc/ansible/roles"),
                "ANSIBLE_COLLECTIONS_PATH": search_path("ANSIBLE_COLLECTIONS_PATH", "collections",
                                                        "~/.ansible/collections:/usr/share/ansible/collections"),
                "PYTHONPATH": search_path("PYTHONPATH", "python", "").rstrip(os.pathsep),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            cmdline=args, event_handler=on_event, ident=phase, quiet=True, suppress_env_files=True,
        )
        emit(phase, "finished", status=result.status, rc=result.rc,
             duration_ms=round((time.monotonic() - started) * 1000))
        if result.rc != 0 or result.status != "successful":
            raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["prepare", "syntax", "check", "recheck", "apply", "verify"])
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    for name in ("INTENT", "TOKEN", "WORKFLOW", "IACSTACK_WORKFLOW_UID"):
        os.environ.pop(name, None)
    work = Path(os.environ["WORK_DIR"])
    deps = work / "ansible-deps"
    manifest = work / "ansible-deps.sha256"
    try:
        if args.phase == "prepare":
            prepare(args.project, deps)
            manifest.write_text(fingerprint(deps) + "\n")
        else:
            if manifest.read_text().strip() != fingerprint(deps):
                emit(args.phase, "error", kind="DependenciesChanged")
                raise SystemExit(1)
            run(args.phase, args.project, deps)
    except Exception as exc:
        emit(args.phase, "error", kind=type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

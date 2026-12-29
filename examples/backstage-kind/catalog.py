#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare a local, reviewable Git catalog. Publication is a separate user action."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

EXAMPLES = Path(__file__).resolve().parent.parent
PATHS = [
    ("terraform-nginx", "Terraform · NGINX", ["main.tf", "index.html"]),
    ("terraform-http-echo", "Terraform · HTTP Echo", ["main.tf"]),
    ("ansible-nginx", "Ansible · NGINX", ["playbook.yml"]),
]
EMPTY = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
MESSAGE = {"type": "string", "enum": ["Hello from Ansible", "Hello from Backstage"],
           "default": "Hello from Ansible"}


def prepare(slug, directory):
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if not re.fullmatch(f"{label}/{label}", slug):
        raise SystemExit("Use owner/repo with lowercase letters, digits and internal hyphens.")
    url = f"https://github.com/{slug}"
    owner, repository = slug.split("/")
    git_ref = dict(provider="github", host="github.com", owner=owner,
                   repository=repository, branch="main")
    directory.mkdir()  # Never reuse or publish an existing directory.
    repo = directory / "catalog"

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    def commit(message):
        git("add", "--", ".")
        git("-c", "user.name=Kind Lab", "-c", "user.email=kind@example.org",
            "commit", "--no-gpg-sign", "-m", message)
        return git("rev-parse", "HEAD")

    repo.mkdir()
    git("init", "-q", "-b", "main", "--object-format=sha1")
    git("config", "core.autocrlf", "false")
    git("remote", "add", "origin", url + ".git")
    for module, _, files in PATHS:
        target = repo / "modules" / module
        target.mkdir(parents=True)
        for filename in files:
            shutil.copyfile(EXAMPLES / module / filename, target / filename)
    revision = commit("Add the three Kind examples")

    entries, bindings = [], []

    def register(kind, key, title, body, requires=None):
        folder = "offerings" if kind == "Offering" else "blueprints"
        target = repo / folder / key / "v1.yaml"
        target.parent.mkdir(parents=True)
        identity = dict(kind=kind, id=key, version="v1")
        document = dict(apiVersion="portal.iacstack.io/v1alpha2", **identity, title=title, **body)
        # JSON is a YAML subset. Hash the exact UTF-8 bytes the plugin will read.
        data = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()
        target.write_bytes(data)
        ref = dict(**identity, digest=hashlib.sha256(data).hexdigest())
        entry = dict(**ref, title=title)
        if requires:
            entry["requires"] = requires
        entries.append(entry)
        return ref

    for module, title, _ in PATHS:
        tool = module.split("-")[0]
        source = dict(repository=url, revision=revision, path="modules/" + module,
                      workflow=tool + "-manual")
        bindings.append(source)
        properties = {"message": MESSAGE} if tool == "ansible" else {}
        offering = register("Offering", module, title + " module", {
            "source": source, "schema": dict(EMPTY, properties=properties),
        })
        register("GoldenPath", module, title, {
            "shared": EMPTY,
            "stacks": [dict(name="stack", offering=offering, dependsOn=[],
                            parameters={key: {"expose": True} for key in properties})],
        }, [offering])

    pinned = commit("Publish the Kind offerings and Golden Paths")
    catalog = {
        "id": "kind", "source": git_ref, "module": url,
        "registry": {"bindings": bindings, "entries": [dict(e, commit=pinned) for e in entries]},
        "destinations": [dict(git_ref, id="kind", cluster="kind", namespace="iacstack-quickstart")],
        "grants": [dict(subject="user:default/squad", mode="consume", destinations=["kind"])],
    }
    config = {"iacstack": {"catalogs": [catalog]}}
    (directory / "registry.yaml").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", help="owner/repository on github.com")
    parser.add_argument("directory", type=Path, help="new local lab directory outside the checkout")
    args = parser.parse_args()
    prepare(args.repository, args.directory)

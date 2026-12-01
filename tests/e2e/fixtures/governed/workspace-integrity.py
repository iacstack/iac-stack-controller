#!/usr/bin/env python3
"""Manifesto do checkout e dos arquivos que vinculam o plano à intenção."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest(workspace, stack_path, revision, binding, intent_hash):
    workspace = Path(workspace).resolve()
    source = workspace / "source"
    root = source / stack_path
    if not root.resolve().is_relative_to(source.resolve()):
        raise ValueError("Raiz fora do checkout")
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Revisão inválida")
    # Não executar configuração Git transportada pelo artifact.
    # Hash de todos os arquivos de fonte, incluindo arquivos não rastreados.
    entries = []
    for directory, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for name in dirs + sorted(files):
            path = Path(directory) / name
            relative = path.relative_to(source).as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise ValueError("Symlink não permitido no workspace: " + relative)
            if stat.S_ISDIR(mode):
                continue
            if not stat.S_ISREG(mode):
                raise ValueError("Arquivo especial não permitido")
            entries.append([relative, bool(mode & 0o111), digest(path)])
    entries.sort()
    hashes = {}
    for name, path in {
        "planHash": workspace / "plan.bin",
        "variablesHash": workspace / "variables.tfvars.json",
        "lockfileHash": root / ".terraform.lock.hcl",
        "documentHash": workspace / "plan.json",
        "contextHash": workspace / "policy-context.json",
    }.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError("Arquivo ausente ou inválido: " + name)
        hashes[name] = digest(path)
    return dict(gitRevision=revision, binding=binding, intentHash=intent_hash,
                sourceHash=hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest(),
                **hashes)


if __name__ == "__main__":
    print(json.dumps(manifest(*sys.argv[1:]), sort_keys=True, separators=(",", ":")))

# Inline bootstrap. Only the platform-selected checkout supplies executable code.
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from contextlib import contextmanager
import shutil

def checkout(source, role):
    print("Checking out",role,flush=True)
    url, revision = source["repository"], source["revision"]
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+/[a-zA-Z0-9._/-]+",url) or not re.fullmatch("[0-9a-f]{40}",revision):
        raise ValueError("source")
    root = base / role
    env = dict(PATH=os.environ["PATH"],HOME=str(base),GIT_TERMINAL_PROMPT="0",GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null",GIT_ALLOW_PROTOCOL="https")
    for name in ("GIT_EXEC_PATH","GIT_SSL_CAINFO"):
        if name in os.environ:
            env[name]=os.environ[name]
    if source.get("authRef"):
        ref = source["authRef"]
        if not re.fullmatch("[a-z0-9][a-z0-9.-]{0,62}",ref):
            raise ValueError("reader")
        env["GIT_CONFIG_GLOBAL"] = str((Path("/etc/iacstack-git")/ref/"config").resolve(strict=True))
    root.mkdir()
    def git(*args):
        return subprocess.run(["git","-c","http.followRedirects=false",*args],cwd=root,env=env,
                              capture_output=True,stdin=subprocess.DEVNULL,check=True,timeout=180).stdout.strip()
    git("init","-q")
    git("fetch","--no-tags","--depth=1",url,revision)
    git("checkout","--detach","--quiet",revision)
    if git("rev-parse","HEAD").decode()!=revision:
        raise ValueError("pin")
    print(role,revision,flush=True)
    return root

@contextmanager
def workspace():
    folder=Path("/tmp/iacstack-attempt")
    folder.mkdir(mode=0o700)
    try:
        yield folder
    finally:
        shutil.rmtree(folder)

if __name__=="__main__":
    os.umask(0o077)
    stage="scripts checkout"
    try:
        with workspace() as tmp:
            base = Path(tmp)
            cfg = json.loads(os.environ["RECIPE"])
            repo = checkout(cfg["scripts"], "scripts")
            path = (repo/cfg["scripts"]["path"]).resolve(strict=True)
            if not (path/"runner.py").resolve(strict=True).is_relative_to(repo):
                raise ValueError("entry")
            sys.path.insert(0,str(path))
            stage=sys.argv[1]
            import runner
            runner.run(cfg,stage,checkout)
    except Exception as error:
        sys.exit("Workflow stopped at "+stage+" ("+type(error).__name__+"). Check the pinned revision, reader identity, runner and volume prerequisites.")

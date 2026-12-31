"""Runner entrypoint for a single explicitly selected disposable lab."""
import importlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path("tests/e2e/platform").resolve()))
import live as v
from rfc_kind import NS, command, k


def main():
    lab = v.l.LAB
    if (not __debug__ or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or os.environ.get("GITHUB_ACTIONS") != "true" or not lab.startswith("iacstack-rfc005-007-p")
            or v.D.resolve() != Path(os.environ["RUNNER_TEMP"]).resolve() / lab
            or (v.D / "created").read_text().strip() != lab
            or os.environ.get("KUBECONFIG") != str(v.D / "kubeconfig")
            or k("config", "current-context").stdout.strip() != "kind-" + lab):
        raise SystemExit("Expected an owned disposable hosted Kind lab with assertions enabled")
    group = os.environ["GROUP"]
    print("subject", group, os.environ["CANDIDATE"], v.b.DRIVER, v.l.ENGINE, v.l.REF, v.l.RUNNER)
    if v.ARGO:
        v.b.setup()
    cfg = json.loads(command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout)
    if not v.test_case(importlib.import_module(group).exercise, cfg):
        raise SystemExit(1)
    print("PASS group", group)


if __name__ == "__main__":
    main()

"""Scans the Terraform module with Checkov and returns a pass or block decision."""

import json
import subprocess

SOURCE = "/workspace/source/website/static/examples/quickstart/module"
result = subprocess.run(
    ["checkov", "--directory", SOURCE, "--framework", "terraform", "--skip-download", "--output", "json"],
    capture_output=True,
    timeout=150,
    check=False,
)
try:
    report = json.loads(result.stdout)
    summary = report["summary"]
    failed = summary["failed"]
    if type(failed) is not int or failed < 0:
        raise ValueError
    if report.get("parsing_errors") or summary.get("parsing_errors", 0):
        raise ValueError
    if result.returncode != (1 if failed else 0):
        raise ValueError
except (KeyError, TypeError, ValueError):
    raise SystemExit("Checkov did not produce a trustworthy result") from None
print("Block" if failed else "Pass")

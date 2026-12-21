"""Purge only transient workspace bundles after an owned lab stack is gone."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def cleanup(bucket, account, session, aws):
    if not re.fullmatch(r"[a-z][a-z0-9-]{3,23}", session):
        raise ValueError("Invalid EKS session.")
    if not re.fullmatch(r"[0-9]{12}", account):
        raise ValueError("Invalid AWS account.")
    prefix = f"iacstack-eks-e2e/{session}/workspace/"
    target = re.compile(
        re.escape(prefix) + r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}/(?:validated|planned|sealed)\.tgz"
    )

    def list_versions():
        return aws("list-object-versions", "--prefix", prefix)

    def entries(data, field):
        return [{"Key": obj["Key"], "VersionId": obj["VersionId"]}
                for obj in data.get(field, []) if target.fullmatch(obj["Key"])]

    data = list_versions()  # The AWS CLI automatically paginates list-object-versions.
    versions = entries(data, "Versions")
    markers = entries(data, "DeleteMarkers")
    # Leave delete markers in place unless all selected data versions were removed.
    for group in (versions, markers):
        for start in range(0, len(group), 1000):
            chunk = group[start:start + 1000]
            # A full S3 batch can exceed Linux's single-argument limit.
            with tempfile.TemporaryDirectory(prefix="iacstack-eks-s3-") as directory:
                request = Path(directory) / "delete.json"
                request.write_text(json.dumps({"Objects": chunk, "Quiet": True}), encoding="utf-8")
                reply = aws("delete-objects", "--delete", f"file://{request}")
            if reply.get("Errors"):
                raise RuntimeError("S3 rejected one or more workspace version deletions.")
    remaining = list_versions()
    if entries(remaining, "Versions") or entries(remaining, "DeleteMarkers"):
        raise RuntimeError("Transient workspace objects still remain.")
    print(f"Cleaned {len(versions)} workspace versions and {len(markers)} delete markers.")


def main():
    bucket, account, session = (os.environ[name] for name in
                                ("EKS_LAB_BUCKET", "AWS_ACCOUNT_ID", "EKS_SESSION_ID"))

    def aws(operation, *args):
        result = subprocess.run(
            ["aws", "s3api", operation, "--bucket", bucket,
             "--expected-bucket-owner", account, "--output", "json", "--no-cli-pager", *args],
            check=True, capture_output=True, text=True,
        )
        return json.loads(result.stdout or "{}")

    try:
        cleanup(bucket, account, session, aws)
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as err:
        if isinstance(err, subprocess.CalledProcessError):
            print(err.stderr.strip(), file=sys.stderr)
        else:
            print(err, file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

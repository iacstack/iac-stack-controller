"""Offline checks only. Live results come from the protected workflow."""
import hashlib
import unittest
from unittest.mock import MagicMock
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run import CASES
from rfc.check import inspect


class Source(unittest.TestCase):
    def test_cumulative_scope_and_experimental_isolation(self):
        self.assertEqual(len(CASES["full"]), 15)
        self.assertEqual(CASES["rfc"][0], "upgrade")
        self.assertFalse(set(CASES["tekton"]) & set(CASES["full"]))

    def test_read_real_contract_by_commit_only(self):
        sha = "e" * 40
        event = dict(name="compose-producer", version="v1", sha256=hashlib.sha256(b"contract-v1").hexdigest())
        spec = dict(alias="compose-direct", operation="Check", stackRef={"name":"compose-consumer"}, upstream=event)
        payload = dict(version="v1", spec=spec, resolvedSource=dict(reference=sha,binding="s3:private"))
        fetch = MagicMock()
        result = fetch.return_value.__enter__.return_value
        result.status = 200
        result.geturl.return_value = f"https://raw.githubusercontent.com/iacstack/iac-stack-controller/{sha}/tests/eks/rfc/expected.txt"
        result.read.return_value = b"contract-v1\n"
        self.assertEqual(inspect(payload,sha,fetch),"NoChanges")
        event["sha256"] = "f" * 64
        self.assertEqual(inspect(payload,sha,fetch),"ChangesDetected")
        result.read.return_value = b"unexpected"
        with self.assertRaises(ValueError):
            inspect(payload,sha,fetch)
        fetch.reset_mock()
        with self.assertRaises(ValueError):
            inspect(payload,"main",fetch)
        spec["operation"] = "Apply"
        with self.assertRaises(ValueError):
            inspect(payload,sha,fetch)
        fetch.assert_not_called()

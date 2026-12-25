"""Offline admission checks for the stdin-only legacy-input rollback guard."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

CHECK = Path(__file__).resolve().parents[1] / "acceptance" / "check_legacy_inputs.py"


def inventory():
    stack = {
        "apiVersion": "iacstack.io/v1alpha1",
        "kind": "IaCStack",
        "metadata": {"name": "private-stack", "namespace": "private-team", "uid": "private-stack-uid"},
        "spec": {
            "sourceRef": {"repository": "private-repo", "path": "module"},
            "inputs": {"private_key": "false", "literal": '{"n":1}', "id": "001"},
            "allowedOverrides": {"id": {"enum": ["001", "002"], "pattern": "[0-9]+", "maxLength": 3}},
        },
        "status": {
            "execution": {
                "workflow": "private-job",
                "closure": "Confirmed",
                "intent": {"inputs": {"id": "002"}},
                "baseIntent": {"inputs": {"id": "001"}},
                "runRequest": {"uid": "private-event-uid"},
            },
            "deletionIntent": {"inputs": {"id": "001"}},
        },
    }
    event = {
        "apiVersion": stack["apiVersion"],
        "kind": "IaCStackRunRequest",
        "metadata": {"name": "private-event", "namespace": "private-team", "uid": "private-event-uid"},
        "spec": {
            "stackRef": {"name": "private-stack", "uid": "private-stack-uid", "generation": 1},
            "runtimeOverrides": {"id": "002"},
        },
        "status": {"phase": "Succeeded"},
    }
    return {"apiVersion": "v1", "kind": "List", "metadata": {}, "items": [stack, event]}


class LegacyInputGuard(unittest.TestCase):
    def invoke(self, doc, passed=False):
        raw = doc if isinstance(doc, bytes) else json.dumps(doc).encode("utf-8")
        p = subprocess.run([sys.executable, "-B", CHECK], input=raw, capture_output=True, timeout=12)
        self.assertNotIn(b"private", p.stdout + p.stderr)
        self.assertNotIn(b"Traceback", p.stderr)
        if passed:
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stderr, b"")
            self.assertTrue(p.stdout.startswith(b"PASS legacy-inputs "))
        else:
            self.assertEqual(p.returncode, 1)
            self.assertEqual(p.stdout, b"")
            self.assertTrue(p.stderr.startswith(b"BLOCK legacy-inputs field="))

    def test_complete_string_inventory_and_omitted_optional_inputs(self):
        doc = inventory()
        self.invoke(doc, True)
        stack, event = doc["items"]
        del stack["spec"]["inputs"], stack["spec"]["allowedOverrides"], stack["status"]
        del event["spec"]["runtimeOverrides"]
        self.invoke(doc, True)
        self.invoke(doc | {"items": []}, True)

    def test_legacy_status_snapshots_even_after_request_gc(self):
        for key in ("intent", "baseIntent", "deletionIntent"):
            with self.subTest(key=key):
                doc = inventory()
                doc["items"].pop()
                status = doc["items"][0]["status"]
                owner = status if key == "deletionIntent" else status["execution"]
                owner[key]["inputs"]["private_value"] = {"private": [1, False]}
                self.invoke(doc)

    def test_nonstring_defaults_and_allowed_values(self):
        for value in (False, 1, 1.25, [], {}, None):
            with self.subTest(kind=type(value)):
                doc = inventory()
                doc["items"][0]["spec"]["inputs"]["private_key"] = value
                self.invoke(doc)
        for values in (["001", True], ["001", ["private"]], ["001", "001"], None, "001"):
            doc = inventory()
            doc["items"][0]["spec"]["allowedOverrides"]["id"]["enum"] = values
            self.invoke(doc)

    def test_pending_and_terminal_overrides(self):
        for phase, values in (("Pending", {"id": 2}), ("Succeeded", {"id": {"private": True}}),
                              ("Rejected", {"id": None}), ("Failed", None), ("Cancelled", {"id": "x"*257}),
                              ("Blocked", {"k"+str(i): "界"*256 for i in range(12)})):
            with self.subTest(phase=phase):
                doc = inventory()
                doc["items"][1]["status"]["phase"] = phase
                doc["items"][1]["spec"]["runtimeOverrides"] = values
                self.invoke(doc)

    def test_untrusted_or_incomplete_inventory_is_never_success(self):
        doc = inventory()
        stack = doc["items"][0]
        for result in (
            b"", b"private", b'{"private":', b'{"private":1,"private":2}', b'{"private":NaN}',
            doc | {"metadata": {"continue": "private-page"}},
            doc | {"metadata": {"remainingItemCount": 1}}, doc | {"items": None},
            doc | {"kind": "IaCStackList"}, doc | {"items": [stack, stack]},
            doc | {"items": [stack | {"kind": "Secret"}]}, doc | {"items": [stack | {"spec": None}]},
            doc | {"items": [stack | {"status": {"execution": {"intent": []}}}]},
        ):
            self.invoke(result)

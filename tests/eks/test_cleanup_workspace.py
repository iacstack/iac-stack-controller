import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cleanup_workspace import cleanup, main


PREFIX = "iacstack-eks-e2e/example/workspace/"
UID = "12345678-abcd-1234-abcd-1234567890ab"


def obj(key, version="v1"):
    return {"Key": key, "VersionId": version}


def purge(aws, session="example"):
    cleanup("test-bucket", "123456789012", session, aws)


class WorkspaceCleanupTests(unittest.TestCase):
    def capture_payloads(self, aws):
        bodies = []
        responses = aws.side_effect

        def side_effect(operation, *args):
            if operation == "delete-objects":
                self.assertEqual(args[0], "--delete")
                self.assertTrue(args[1].startswith("file://"))
                bodies.append(json.loads(Path(args[1][7:]).read_text(encoding="utf-8")))
            return next(responses)

        aws.side_effect = side_effect
        return bodies

    def test_exact_session_bundles_and_versions_only(self):
        bundle = PREFIX + UID + "/planned.tgz"
        versions = [obj(bundle), obj(bundle, "v2"),
                    obj(PREFIX + UID + "/state.tfstate"), obj(PREFIX + UID + "/active.tflock"),
                    obj(PREFIX + UID + "/diagnostics.log"),
                    obj(bundle.replace("example/", "other/")),
                    obj(bundle.replace("/workspace/", "/artifacts/"))]
        marker = obj(bundle, "marker")
        aws = Mock(side_effect=[{"Versions": versions, "DeleteMarkers": [marker]}, {}, {}, {}])
        bodies = self.capture_payloads(aws)
        purge(aws)
        self.assertEqual(aws.call_args_list[0].args, ("list-object-versions", "--prefix", PREFIX))
        self.assertEqual(bodies[0]["Objects"], versions[:2])
        self.assertEqual(bodies[1]["Objects"], [marker])

    def test_chunks_at_s3_limit(self):
        items = [obj(PREFIX + UID + "/validated.tgz", str(n)) for n in range(1001)]
        aws = Mock(side_effect=[{"Versions": items}, {}, {}, {}])
        bodies = self.capture_payloads(aws)
        purge(aws)
        self.assertEqual([len(body["Objects"]) for body in bodies], [1000, 1])

    def test_large_batch_reaches_cli_as_file(self):
        session = "a" * 24
        prefix = PREFIX.replace("/example/", f"/{session}/")
        versions = [obj(prefix + UID + "/validated.tgz", f"version-{number:056d}")
                    for number in range(1000)]
        self.assertGreater(len(json.dumps({"Objects": versions}).encode()), 128 * 1024)
        paths = []
        operations = []

        def run(command, **kwargs):
            operation = command[2]
            operations.append(operation)
            if operation == "delete-objects":
                arg = command[command.index("--delete") + 1]
                self.assertTrue(arg.startswith("file://"))
                path = Path(arg[7:])
                paths.append(path)
                self.assertEqual(json.loads(path.read_text())["Objects"], versions)
                return Mock(stdout="{}")
            self.assertEqual(operation, "list-object-versions")
            return Mock(stdout=json.dumps({"Versions": versions} if len(operations) == 1 else {}))

        with patch.dict("os.environ", EKS_LAB_BUCKET="test-bucket",
                        AWS_ACCOUNT_ID="123456789012", EKS_SESSION_ID=session), \
                patch("cleanup_workspace.subprocess.run", side_effect=run):
            main()
        self.assertEqual(operations, ["list-object-versions", "delete-objects", "list-object-versions"])
        self.assertFalse(paths[0].exists())

    def test_partial_errors_fail_without_removing_markers(self):
        key = PREFIX + UID + "/sealed.tgz"
        aws = Mock(side_effect=[{"Versions": [obj(key)], "DeleteMarkers": [obj(key, "mark")]},
                                {"Errors": [{"Code": "AccessDenied"}]}])
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            purge(aws)
        self.assertEqual(aws.call_count, 2)

    def test_invalid_session_never_calls_aws(self):
        aws = Mock()
        with self.assertRaises(ValueError):
            purge(aws, "../other")
        aws.assert_not_called()

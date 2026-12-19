import json
import unittest
from unittest.mock import Mock

from cleanup_workspace import cleanup


PREFIX = "iacstack-eks-e2e/example/workspace/"
UID = "12345678-abcd-1234-abcd-1234567890ab"


def obj(key, version="v1"):
    return {"Key": key, "VersionId": version}


def purge(aws, session="example"):
    cleanup("test-bucket", "123456789012", session, aws)


class WorkspaceCleanupTests(unittest.TestCase):
    def test_exact_session_bundles_and_versions_only(self):
        bundle = PREFIX + UID + "/planned.tgz"
        versions = [obj(bundle), obj(bundle, "v2"),
                    obj(PREFIX + UID + "/state.tfstate"), obj(PREFIX + UID + "/active.tflock"),
                    obj(PREFIX + UID + "/diagnostics.log"),
                    obj(bundle.replace("example/", "other/")),
                    obj(bundle.replace("/workspace/", "/artifacts/"))]
        marker = obj(bundle, "marker")
        aws = Mock(side_effect=[{"Versions": versions, "DeleteMarkers": [marker]}, {}, {}, {}])
        purge(aws)
        self.assertEqual(aws.call_args_list[0].args, ("list-object-versions", "--prefix", PREFIX))
        self.assertEqual(json.loads(aws.call_args_list[1].args[-1])["Objects"], versions[:2])
        self.assertEqual(json.loads(aws.call_args_list[2].args[-1])["Objects"], [marker])

    def test_chunks_at_s3_limit(self):
        items = [obj(PREFIX + UID + "/validated.tgz", str(n)) for n in range(1001)]
        aws = Mock(side_effect=[{"Versions": items}, {}, {}, {}])
        purge(aws)
        self.assertEqual([len(json.loads(aws.call_args_list[i].args[-1])["Objects"])
                          for i in (1, 2)], [1000, 1])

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

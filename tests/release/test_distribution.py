# SPDX-License-Identifier: Apache-2.0
"""Exercise the hosted coordinator without a token or any publication."""
import os
import sys
import unittest
from unittest.mock import patch
import test_custody as fixtures

sys.path.insert(0, str(fixtures.ROOT / "tools/delivery"))
import distribution as d
import reconcile as r


class Distribution(unittest.TestCase):
    def test_reject_changed_attempt(self):
        with patch.object(r.origin, "current"), self.assertRaises(ValueError):
            r.verify(get=lambda _: dict(id=r.RUN, run_attempt=2))

    def test_reject_missing_or_duplicate_receipt(self):
        for raw in (b"", b'Z {"cases":[]}\nZ {"cases":[]}'):
            with self.assertRaises(ValueError):
                r.receipt_log(1, raw)

    def test_require_only_protected_main(self):
        path = "environments/controller-release"
        rule = dict(name="main", type="branch")
        api = {path: dict(name="controller-release", deployment_branch_policy=dict(
                    protected_branches=False, custom_branch_policies=True)),
               path + "/deployment-branch-policies": dict(total_count=1, branch_policies=[rule]),
               "branches/main": dict(protected=True)}
        with patch.dict(d.g, gh=api.__getitem__):
            d.deployment_guard()
            for key, value in (("name", "*"), ("type", "tag")):
                with patch.dict(rule, {key: value}), self.assertRaises(ValueError):
                    d.deployment_guard()
            api["branches/main"]["protected"] = False
            with self.assertRaises(ValueError):
                d.deployment_guard()

    def test_no_pr_authority(self):
        with patch.dict(os.environ, GITHUB_EVENT_NAME="pull_request"):
            for action in ("select", "stage", "source", "export", "publish"):
                with self.assertRaises(ValueError):
                    d.main(action)

    def test_unrelated_change_is_not_g2(self):
        with patch.dict(d.g, gh=lambda url: (dict(object=dict(sha="b"*40)) if
                                             url.startswith("git/") else dict(status="behind"))):
            with self.assertRaises(ValueError):
                d.approved(dict(controlPlaneSHA="a"*40), 1)

    @patch.dict(os.environ, LEGAL=fixtures.H)
    @patch.object(d, "VERSION", fixtures.V)
    def test_split_packet(self):
        f = fixtures.Custody()
        self.addCleanup(f.doCleanups)
        f.setUp()
        h = fixtures.H
        rows = {}
        for target in d.CLIENTS:
            name = d.g["plugin"]["filename"](d.VERSION, target)
            client = dict(platform=target, version=d.VERSION, candidateSHA=f.identity["candidateSHA"],
                          status="PASS", assetSHA256=f.frozen["cliAssets"][name], cleanInstall=True,
                          pluginDiscovered=True, helpVerified=True, versionVerified=True)
            row = rows[target] = dict(identity=f.identity, client=client, transport=h)
            if target.startswith("linux/"):
                arch = target.split("/")[1]
                native = row["native"] = f.parts[arch]
                native["cliAssets"] = {name: client["assetSHA256"]}
                item = dict(config="sha256:"+h, inventorySHA256=h, nativeIndex="sha256:"+h,
                            installedPackages=5)
                up = row["upstream"] = dict(images={arch+"/"+n: item for n in d.k.IMAGES}, runnerCLI=h)
                if target == d.SOURCE:
                    row["sourceTransport"] = h
                    up.update(payload=dict(bytes=1, files=1, indexSHA256=h),
                              archive="iac-stack-controller_"+"a"*40+"_source.tar.gz")
                    native["upstreamSHA256"] = d.hash_json(up)
        with patch.dict(d.g["manifest_check"].__globals__, is_native=lambda v: v == fixtures.V):
            data = d.packet(rows, f.identity)
        self.assertEqual(data["cliAssets"], f.frozen["cliAssets"])
        self.assertEqual(data["digests"], f.frozen["digests"])
        self.assertEqual(data["originalCoverage"], "failure")
        rows["windows/arm64"]["client"]["cleanInstall"] = False
        with self.assertRaisesRegex(ValueError, "Incomplete CLI"):
            d.packet(rows, f.identity)
        del rows["windows/arm64"]
        with self.assertRaisesRegex(ValueError, "Missing native"):
            d.packet(rows, f.identity)


if __name__ == "__main__":
    unittest.main()

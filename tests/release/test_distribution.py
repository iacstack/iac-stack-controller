# SPDX-License-Identifier: Apache-2.0
"""Offline checks of direct platform delivery. No credentials or writes to GitHub."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/delivery"))
import distribution as d


class Distribution(unittest.TestCase):
    def setUp(self):
        self.ref = d.g["source_id"](d.root)
        self.version = "v0.8.7"
        self.identity = dict(self.ref, version=self.version)
        self.env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_JOB="select",
                        GITHUB_REPOSITORY=d.g["REPO"], GITHUB_REF="refs/heads/main",
                        GITHUB_WORKFLOW_REF=d.g["REPO"]+"/"+d.PATH+"@refs/heads/main",
                        GITHUB_REF_PROTECTED="true", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="121",
                        REVISION=self.ref["candidateSHA"], GITHUB_SHA=self.ref["candidateSHA"],
                        GITHUB_WORKFLOW_SHA=self.ref["candidateSHA"])
        for context in (patch.dict(os.environ, self.env), patch.object(d, "VERSION", self.version),
                        patch.object(d, "PHASE", "linux")):
            context.start()
            self.addCleanup(context.stop)

    def test_dispatch(self):
        self.assertEqual(d.context("select"), self.identity)
        for key, value in (("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_RUN_ATTEMPT", "2"),
                           ("GITHUB_REF_PROTECTED", "false"), ("REVISION", "0"*40), ("GITHUB_JOB", "native")):
            with patch.dict(os.environ, {key: value}), self.assertRaises(ValueError):
                d.context("select")
        for value in ("v0.8.6", "0.8.7", "v0.8.7-rc.1", "v0.8.07"):
            with patch.object(d, "VERSION", value), self.assertRaises(ValueError):
                d.context("select")
        with patch.object(d, "VERSION", "v0.10.0"):
            self.assertEqual(d.context("select")["version"], "v0.10.0")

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

    def test_platform_metadata(self):
        names = set()
        for phase in d.PHASES:
            with tempfile.TemporaryDirectory() as tmp, patch.object(d, "PHASE", phase), patch.object(
                    d, "BASE", Path(tmp)), patch.dict(d.cli, verify_archive=lambda *args: None):
                for cpu in d.k.CPUS:
                    (d.BASE / cpu).mkdir()
                    (d.BASE / cpu / d.cli["filename"](self.version, phase+"/"+cpu)).write_bytes(cpu.encode())
                folder = d.BASE / "assets"
                result = d.clients(self.identity, folder)
                self.assertEqual(set(result), d.asset_names(self.version, phase))
                self.assertTrue(names.isdisjoint(result))
                names.update(result)
                manifest, sums = d.metadata_names(phase)
                platforms = json.loads((folder / manifest).read_bytes())["spec"]["platforms"]
                self.assertEqual({x["selector"]["matchLabels"]["arch"] for x in platforms}, set(d.k.CPUS))
                self.assertEqual({x["selector"]["matchLabels"]["os"] for x in platforms}, {phase})
                self.assertEqual((folder / sums).read_bytes(), d.cli["checksum_list"](
                    {n: value for n, value in result.items() if n != sums}))
        self.assertEqual(len(names), 12)

    def test_prior_release(self):
        latest = dict(tag_name=self.version, draft=False, prerelease=False, immutable=False, assets=[])
        api = {"releases/latest": latest, "commits/"+self.version: dict(sha=self.ref["candidateSHA"])}
        with patch.dict(d.g, gh=api.__getitem__):
            with self.assertRaises(ValueError):
                d.current(self.identity)
            for phase, prior in (("windows", "linux"), ("darwin", "windows")):
                with patch.object(d, "PHASE", phase):
                    with self.assertRaises(ValueError):
                        d.current(self.identity)
                    for name in d.asset_names(self.version, prior):
                        latest["assets"].append(dict(name=name, digest="sha256:"+"1"*64, state="uploaded"))
                    d.current(self.identity)
                    with patch.dict(latest, immutable=True), self.assertRaises(ValueError):
                        d.current(self.identity)
                    with patch.dict(api["commits/"+self.version], sha="0"*40), self.assertRaises(ValueError):
                        d.current(self.identity)
                    with patch.dict(latest, assets=latest["assets"]*2), self.assertRaises(ValueError):
                        d.current(self.identity)

    def test_incomplete_pair_stops_before_write(self):
        with patch.object(d, "deployment_guard"), patch.object(d, "registry") as push, patch.object(
                d, "current") as check, tempfile.TemporaryDirectory() as tmp, patch.object(
                d, "BASE", Path(tmp)), self.assertRaises((FileNotFoundError, ValueError)):
            try:
                d.publish(self.identity)
            finally:
                push.assert_not_called()
                check.assert_not_called()


if __name__ == "__main__":
    unittest.main()

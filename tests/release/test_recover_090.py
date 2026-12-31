# SPDX-License-Identifier: Apache-2.0
"""Offline negative and sequencing tests for the one-incident release proposal."""
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
r = runpy.run_path(str(ROOT / ".github/ci/recover-090.py"))["main"].__globals__
h, d, g = r["h"], r["d"], r["g"]
SHA = "1" * 40
RUN = "1001001"
SELECTION = {p: (str(n), str(n) * 64) for n, p in enumerate(d.PHASES, 1)}
EVIDENCE = "4" * 64


class Recovery(unittest.TestCase):
    def setUp(self):
        env = dict(GITHUB_RUN_ID=RUN, GITHUB_RUN_ATTEMPT="1", RUNNER_ENVIRONMENT="github-hosted",
                   GITHUB_REF="refs/heads/main", GITHUB_REF_PROTECTED="true", GITHUB_ACTOR=h.REVIEWER,
                   GITHUB_TRIGGERING_ACTOR=h.REVIEWER, GITHUB_REPOSITORY=h.REPO, GITHUB_JOB="recover090",
                   GITHUB_EVENT_NAME="workflow_dispatch", CONTROL_REVISION=SHA, GITHUB_SHA=SHA,
                   GITHUB_WORKFLOW_SHA=SHA, CONFIRM_RECOVERY=r["FAILED"], REVISION=r["PRODUCT"],
                   GITHUB_WORKFLOW_REF=h.REPO + "/" + r["WORKFLOW"] + "@refs/heads/main",
                   VERSION=h.VERSION, APPROVED_EVIDENCE=EVIDENCE,
                   **{k.upper()+"_REVIEW": ":".join(v) for k, v in SELECTION.items()})
        for ctx in (patch.dict(os.environ, env), patch.object(d, "VERSION", h.VERSION)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_control_and_original_selection(self):
        def git(root, cmd, *args):
            if cmd == "rev-parse":
                return SHA if args[0] == "HEAD" else r["TREE"]
            return {"merge-base": r["PRODUCT"], "status": "", "diff": "\n".join(r["CONTROL_FILES"])}[cmd]

        approval = h.proof.digest(dict(reviews=SELECTION, evidence=EVIDENCE))
        with patch.dict(g, git=git), patch.dict(r, APPROVAL=approval):
            self.assertEqual(r["context"](os.environ), SELECTION)
            for key, value in [("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_SHA", r["PRODUCT"]),
                               ("CONTROL_REVISION", r["PRODUCT"]), ("REVISION", SHA),
                               ("GITHUB_REF_PROTECTED", "false"), ("GITHUB_ACTOR", "other"),
                               ("GITHUB_TRIGGERING_ACTOR", "other"), ("GITHUB_JOB", "promote090"),
                               ("DARWIN_REVIEW", ""), ("WINDOWS_REVIEW", "8:"+"5"*64),
                               ("APPROVED_EVIDENCE", "6"*64), ("CONFIRM_RECOVERY", "1")]:
                with self.subTest(key=key), self.assertRaises(ValueError):
                    r["context"](dict(os.environ, **{key: value}))
            with patch.dict(r, CONTROL_FILES={"unexpected"}):
                with patch.dict(g, git=lambda root, cmd, *args: "Dockerfile" if cmd == "diff" else git(root, cmd, *args)):
                    with self.assertRaisesRegex(ValueError, "delta"):
                        r["context"](os.environ)

    def test_incident_and_repeated_dispatch(self):
        current = dict(id=int(RUN), head_sha=SHA, head_branch="main", path=r["WORKFLOW"], status="in_progress",
                       actor={"login": h.REVIEWER}, triggering_actor={"login": h.REVIEWER}, run_attempt=1)
        old = dict(current, id=int(r["FAILED"]), path=d.PATH, head_sha=r["PRODUCT"], event="workflow_dispatch",
                   repository={"full_name": h.REPO}, head_repository={"full_name": h.REPO},
                   status="completed", conclusion="failure")
        job = dict(id=r["JOB"], run_id=old["id"], run_attempt=1, head_sha=r["PRODUCT"],
                   name="Publish 090", conclusion="failure",
                   steps=[dict(name="Run python3 -B tools/delivery/hosted_090.py promote", conclusion="failure")])
        runs = dict(total_count=1, workflow_runs=[current])
        pages = {"branches/main": {"commit": {"sha": SHA}}, "actions/runs/"+r["FAILED"]: old,
                 "actions/jobs/"+str(r["JOB"]): job,
                 "actions/workflows/recover-090.yml/runs?event=workflow_dispatch&per_page=2": runs}
        with patch.object(d, "deployment_guard"), patch.dict(g, gh=pages.__getitem__):
            r["incident"](SHA, RUN)
            for obj, change in [(runs, {"total_count": 2}), (current, {"head_sha": r["PRODUCT"]}),
                                (old, {"conclusion": "success"}), (job, {"steps": []}), (job, {"run_attempt": 2})]:
                with patch.dict(obj, change), self.assertRaises(ValueError):
                    r["incident"](SHA, RUN)

    def test_no_registry_writes_or_reuse_of_existing_release(self):
        job = yaml.safe_load((ROOT/r["WORKFLOW"]).read_text())["jobs"]["recover090"]
        self.assertEqual(job["permissions"], {"actions": "read", "contents": "write", "deployments": "read"})
        self.assertEqual(job["environment"], "controller-release")
        entry = d.release["create_draft"]
        with patch.dict(entry.__globals__, api=Mock(return_value=[{"tag_name": h.VERSION}])), \
             patch.dict(entry.__globals__["gate"], git=Mock(return_value="")):
            with self.assertRaisesRegex(ValueError, "existing release"):
                entry(h.VERSION, r["APPROVAL"], r["IDENTITY"], r["PRODUCT"], fresh=True)

    def test_registry_must_match_all_six_pins(self):
        keys = [*h.k.IMAGES, "chart"]
        m = dict(source_oci_digest="sha256:"+"0"*64,
                 digests={key: "sha256:"+str(i)*64 for i, key in enumerate(keys, 1)})
        tags = [m["source_oci_digest"], *m["digests"].values()]
        with patch.dict(r, MANIFEST=h.proof.digest(m)), patch.object(r["subprocess"], "check_output") as check:
            for i in range(7):
                check.reset_mock()
                check.side_effect = [json.dumps(dict(digest=v if n != i else "wrong")).encode()
                                     for n, v in enumerate(tags)]
                if i < 6:
                    with self.assertRaisesRegex(ValueError, "Registry tag"):
                        r["registry_tags"](m)
                else:
                    r["registry_tags"](m)
                    self.assertEqual(check.call_count, 6)
                    for call in check.call_args_list:
                        self.assertEqual(call.args[0][0:4], ["oras", "manifest", "fetch", "--descriptor"])
                        self.assertNotIn("GH_TOKEN", call.kwargs["env"])

    def test_only_cli_after_preflight(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)/"assets"
            folder.mkdir()
            packets = {}
            for phase in SELECTION:
                names = d.asset_names(h.VERSION, phase)
                for n in names:
                    (folder/n).write_bytes(n.encode())
                packets[phase] = dict(assets={n:g["sha"](folder/n) for n in names}, manifest={}, index="demo")
            def collect(identity, phase, run, draft, digest, sealed):
                self.assertEqual(identity, r["IDENTITY"])
                self.assertTrue(sealed)
                return packets[phase]
            with patch.dict(r, context=lambda env: SELECTION, incident=Mock(), transport=Mock(return_value=packets),
                            registry_tags=Mock(), verify_published=Mock()), \
                 patch.dict(g, check_frozen_index=Mock()), patch.object(d, "BASE", Path(temp)), \
                 patch.object(h, "collect", collect), patch.object(h, "finish_release") as finish, \
                 patch.object(d, "publish_registry", side_effect=AssertionError("must not republish")):
                r["verify_published"].side_effect = ValueError("pull failed")
                with self.assertRaisesRegex(ValueError, "pull failed"):
                    r["main"]()
                finish.assert_not_called()
                r["verify_published"].side_effect = None
                r["main"]()
                self.assertEqual(finish.call_count, 1)
                self.assertEqual(finish.call_args.args[0]["candidateSHA"], r["PRODUCT"])
                self.assertEqual(len(finish.call_args.args[3]), 12)
                self.assertIn("recheck", finish.call_args.kwargs)
                finish.reset_mock()
                next(folder.iterdir()).write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "files changed"):
                    r["main"]()
                finish.assert_not_called()


if __name__ == "__main__":
    unittest.main()

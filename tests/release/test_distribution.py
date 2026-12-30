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
    def test_observe_new_protected_review_after_build(self):
        data = dict(run=17, controlPlaneSHA="a"*40, candidateSHA="b"*40)
        path = f"licensing/artifact-reviews/{d.VERSION}-{d.hash_json(data)}.json"
        new = "c"*40
        record = dict(packet=data, releaseNotes=d.VERSION + " " + data["candidateSHA"])
        responses = [dict(object=dict(sha=data["controlPlaneSHA"])),
                     dict(object=dict(sha=new)), dict(status="ahead", files=[dict(filename=path, status="added")]),
                     dict(protected=True)]
        with patch.dict(os.environ, GITHUB_JOB="native"), patch("time.sleep"), patch.dict(
                d.g["gh"].__globals__, github_read=lambda _: d.k.encode(responses.pop(0))), patch.dict(
                d.g, trusted_main=lambda _: (record, new, None), review_check=lambda *args: None):
            with self.assertRaises(TimeoutError):
                d.approved(data, 1)
            self.assertEqual(d.approved(data, 60), new)
            self.assertEqual(responses, [])

    def test_require_finished_original_build(self):
        repo = dict(full_name=d.g["REPO"])
        run = dict(repository=repo, head_repository=repo, event="workflow_dispatch", path=d.PATH,
                   run_attempt=1, head_branch="main", head_sha="a"*40, conclusion="success")
        data = dict(run=17, controlPlaneSHA="a"*40)
        with patch.dict(d.g, gh=lambda _: run):
            d.check_build(data)
            for key, wrong in (("run_attempt", 2), ("conclusion", "failure"), ("head_sha", "b"*40),
                               ("head_branch", "other"), ("event", "push"), ("path", d.PROMOTE)):
                with patch.dict(run, {key: wrong}), self.assertRaises(ValueError):
                    d.check_build(data)

    def test_no_release_without_exact_review(self):
        with patch.dict(os.environ, PACKET="a"*64, CUSTODY_IDENTITY="inert"), patch.object(
                d, "deployment_guard"), patch.object(d, "check_build"), patch.object(
                d, "envelope", return_value={"run": 12}), patch.object(
                d.k, "artifact", return_value={"run": 12}), patch.object(d.sealed, "fetch") as fetch:
            with self.assertRaises(ValueError):
                d.authorize_transport({"run": 12}, 1)
            fetch.assert_not_called()

    def test_sealed_roundtrip_after_disk_loss(self):
        import tempfile
        import subprocess
        import zipfile
        from pathlib import Path

        def pair():
            raw = subprocess.check_output(["age-keygen"], stderr=subprocess.PIPE)
            public = subprocess.check_output(["age-keygen", "-y"], input=raw)
            return raw.decode(), public.decode().strip()

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            key, public = pair()
            encrypted = home / "linux-amd64.age"
            with tempfile.TemporaryDirectory() as disk:
                local = Path(disk)
                (local / "payload").mkdir()
                (local / "payload/native.zip").write_bytes(b"inert fixture")
                (local / "excluded").write_bytes(b"not a release file")
                expected = d.index(local, {"payload"})
                digest = d.sealed.seal(local, {"payload"}, encrypted, public)
            self.assertFalse(local.exists())
            with zipfile.ZipFile(home / "export.zip", "w") as z:
                z.write(encrypted, encrypted.name)
            raw = (home / "export.zip").read_bytes()
            item = dict(id=18, digest="sha256:" + d.k.digest(raw), size_in_bytes=len(raw))
            encrypted.unlink()
            with patch("subprocess.run", side_effect=lambda *a, **kw: kw["stdout"].write(raw)):
                with patch.dict(item, digest="sha256:"+"0"*64), self.assertRaises(ValueError):
                    d.sealed.fetch(item, home, "linux-amd64", digest)
                d.sealed.fetch(item, home, "linux-amd64", digest)
            d.sealed.restore(encrypted, home / "output", key, expected)
            self.assertEqual((home / "output/payload/native.zip").read_bytes(), b"inert fixture")
            self.assertFalse((home / "output/excluded").exists())
            with self.assertRaises(ValueError):
                d.sealed.restore(encrypted, home / "wrong", key, "0"*64)
            with self.assertRaises(subprocess.CalledProcessError):
                d.sealed.restore(encrypted, home / "other", pair()[0], expected)
            encrypted.write_bytes(encrypted.read_bytes()[:-1])
            with self.assertRaises(subprocess.CalledProcessError):
                d.sealed.restore(encrypted, home / "partial", key, expected)
            self.assertFalse((home / "partial").exists())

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
            for action in ("select", "stage", "source", "export", "publish", "append"):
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
        self.assertEqual(data["digests"], f.frozen["digests"])
        self.assertEqual(data["originalCoverage"], "failure")
        self.assertEqual(set(data["cliAssets"]), {"iacstack.yaml", "kubectl-iacstack-SHA256SUMS"} |
                         {name for name in f.frozen["cliAssets"] if "-linux-" in name})
        prior = dict(assets=data["cliAssets"].copy(), manifest=data["manifest"], releaseID=123,
                     packets=[d.hash_json(data)])
        for phase in ("windows", "darwin"):
            clients = d.targets(phase)
            zips = {}
            rows = {}
            for target in clients:
                name = d.g["plugin"]["filename"](d.VERSION, target)
                zips[name] = f.frozen["cliAssets"][name]
                client = dict(client, platform=target, assetSHA256=zips[name])
                rows[target] = dict(identity=f.identity, client=client, transport=h)
            with patch.object(d, "CLIENTS", clients), patch.object(d, "PHASE", phase), patch.dict(
                    os.environ, PRIOR=d.encode(prior).decode()):
                extra = d.packet(rows, f.identity)
                self.assertEqual(extra["prior"], prior)
                self.assertEqual(len(extra["cliAssets"]), 4)
                self.assertFalse(set(extra["cliAssets"]) & set(prior["assets"]))
                files = d.k.metadata(zips, f.identity, system=phase)
                manifest = d.json.loads(files[f"iacstack-{phase}.yaml"])
                self.assertEqual([e["selector"]["matchLabels"]["os"] for e in manifest["spec"]["platforms"]],
                                 [phase, phase])
                with patch.dict(os.environ, PRIOR='{"packets":[]}'), self.assertRaises(ValueError):
                    d.packet(rows, f.identity)
                with patch.dict(os.environ, PRIOR=d.encode(dict(prior, assets=zips)).decode()), self.assertRaises(ValueError):
                    d.packet(rows, f.identity)
                rows[clients[1]]["client"]["cleanInstall"] = False
                with self.assertRaisesRegex(ValueError, "Incomplete CLI"):
                    d.packet(rows, f.identity)
                del rows[clients[1]]
                with self.assertRaisesRegex(ValueError, "Missing native"):
                    d.packet(rows, f.identity)
                prior["assets"].update(extra["cliAssets"])
                prior["packets"].append(d.hash_json(extra))
                client = dict(client, cleanInstall=True)
        self.assertEqual(len(prior["assets"]), 12)
        self.assertEqual({name: digest for name, digest in prior["assets"].items() if name.endswith(".zip")},
                         {name: digest for name, digest in f.frozen["cliAssets"].items() if name.endswith(".zip")})

    def test_wrong_release_or_immutable_or_changed_assets(self):
        item = dict(tag_name=d.VERSION, draft=False, prerelease=False, immutable=False, id=4, assets=[])
        with patch.dict(d.g, gh=lambda url: item if url == "releases/latest" else dict(sha="a"*40)):
            self.assertEqual(d.current_release("a"*40, {}, 4), 4)
            for change in (dict(immutable=True), dict(id=2), dict(prerelease=True), dict(tag_name="v0.8.5")):
                with patch.dict(item, change), self.assertRaises(ValueError):
                    d.current_release("a"*40, {}, 4)
            with self.assertRaises(ValueError):
                d.current_release("a"*40, {"lost.zip": fixtures.H}, 4)
            with self.assertRaises(ValueError):
                d.current_release("b"*40, {}, 4)

    def test_scope_and_runner_order(self):
        self.assertEqual(d.PHASES, ("linux", "windows", "darwin"))
        self.assertEqual({t for p in d.PHASES for t in d.targets(p)}, d.g["plugin"]["SUPPORTED"])
        for phase in d.PHASES:
            self.assertEqual(len(d.RUNNERS[phase]), 2)
            with patch.object(d, "PHASE", phase), self.assertRaises(ValueError):
                d.previous_phases({}, [d.SCOPE]*4, None)
        with self.assertRaises(ValueError):
            d.targets("other")


if __name__ == "__main__":
    unittest.main()

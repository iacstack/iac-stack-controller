# SPDX-License-Identifier: Apache-2.0
import io
import runpy
import tarfile
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
release = runpy.run_path(str(ROOT / '.github/ci/hosted-085.py'))
kind = runpy.run_path(str(ROOT / 'tests/release/kind_085.py'))


class Hosted085(unittest.TestCase):
    def test_version_and_context(self):
        env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_JOB="package",
                   GITHUB_REPOSITORY=release["gate"]["REPO"], GITHUB_REF="refs/heads/main",
                   VERSION="v0.8.5", GITHUB_WORKFLOW_REF=release["gate"]["REPO"] +
                   "/" + release["WORKFLOW"] + "@refs/heads/main")
        release["context"](env, "package")
        for key in env:
            with self.subTest(key=key), self.assertRaises(ValueError):
                release["context"]({**env, key: "other"}, "package")

    def test_approval_binds_actor_main_and_packet(self):
        env = dict(GITHUB_ACTOR='maintainer', GITHUB_SHA='a' * 40, GITHUB_RUN_ID='123')
        digest = 'b' * 64
        candidate = dict(id=124, event='workflow_dispatch', path=release['WORKFLOW'],
                         head_repository=dict(full_name=release['gate']['REPO']), head_branch='main',
                         actor=dict(login='maintainer'), head_sha=env['GITHUB_SHA'], conclusion='success',
                         display_title='Approve v0.8.5 ' + digest)
        self.assertTrue(release['approved'](candidate, env, digest))
        self.assertFalse(release['approved'](candidate, env, 'c' * 64))
        for key, value in dict(id=123, event='push', path='different.yml', head_branch='feature',
                               actor=dict(login='other'), head_repository=dict(full_name='other/repo'),
                               head_sha='b' * 40, conclusion='failure', display_title='Approve v0.8.0').items():
            with self.subTest(key=key):
                self.assertFalse(release['approved']({**candidate, key: value}, env, digest))

    def test_read_individual_crds_and_reject_missing_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / 'test.tgz'
            for count in (7, 6):
                with tarfile.open(chart, 'w:gz') as tar:
                    for i in range(count):
                        data = yaml.safe_dump(dict(kind='CustomResourceDefinition', metadata=dict(name=str(i)))).encode()
                        member = tarfile.TarInfo(f'iacstack-controller/crds/{i}.yaml')
                        member.size = len(data)
                        tar.addfile(member, io.BytesIO(data))
                if count == 7:
                    self.assertEqual(len(kind['packaged_crds'](chart)), 7)
                else:
                    with self.assertRaises(RuntimeError):
                        kind['packaged_crds'](chart)

    def test_plan_review(self):
        initial = 'iacstack-demo nginx:1.28-alpine 3 to add, 0 to change, 0 to destroy\nreplicas = "2"'
        drift = 'iacstack-demo 0 to add, 1 to change, 0 to destroy\nreplicas = "5" -> "2"'
        for plan, correction in [(initial, False), (drift, True)]:
            kind['review'](plan, 'web-stack', correction)
            with self.assertRaises(RuntimeError):
                kind['review'](plan.replace('"2"', '"20"'), 'web-stack', correction)
            with self.assertRaises(RuntimeError):
                kind['review'](plan.replace('0 to destroy', '1 to destroy'), 'web-stack', correction)

    def test_notes(self):
        body = release['notes'](dict(candidateSHA='d' * 40), dict(source_oci_digest='digest',
            source_archive_sha256='e' * 64, digests={'controller': 'image', 'chart': 'chart'}))
        self.assertIn('charts/iacstack-controller:0.8.5', body)
        self.assertIn('iacstack-controller:v0.8.5', body)
        self.assertIn('Upgrading from 0.8.0', body)
        self.assertIn('quickstart-nginx', body)


if __name__ == '__main__':
    unittest.main()

# SPDX-License-Identifier: Apache-2.0
import copy
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('correspondence', ROOT / '.github/ci/verify-v050-source-equivalence.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Correspondence(unittest.TestCase):
    def test_real_fixed_git_inputs_and_exact_metadata(self):
        result = m.source_proof(ROOT)
        self.assertEqual(len(result['program_inputs']['files']), 57)
        self.assertEqual(result['program_inputs']['sha256'], '5ec3aaba4650ebbe9fe70a410fc1e4cd7e8bf646ee724743979f0370dc33e3c2')
        self.assertTrue(result['dockerfile']['labels_only'])

    def test_changed_production_input_fails(self):
        original = subprocess.check_output
        def changed(command, **kw):
            value = original(command, **kw)
            if command[-1] == m.PRODUCT + ':go.mod':
                value += b'\n// changed graph\n'
            return value
        with mock.patch.object(m.subprocess, 'check_output', side_effect=changed):
            with self.assertRaisesRegex(ValueError, 'Production input changed'):
                m.source_proof(ROOT)

    def test_changed_docker_command_fails(self):
        original = subprocess.check_output
        def changed(command, **kw):
            value = original(command, **kw)
            return value.replace(b'CGO_ENABLED=0', b'CGO_ENABLED=1') if command[-1] == m.PRODUCT + ':Dockerfile' else value
        with mock.patch.object(m.subprocess, 'check_output', side_effect=changed):
            with self.assertRaisesRegex(ValueError, 'Unreviewed build/metadata'):
                m.source_proof(ROOT)

    def job_fixture(self):
        run = dict(id=m.KIND_RUN, head_sha=m.BASE, head_branch='main', event='schedule', path='.github/workflows/iacstack-kind-e2e.yml',
                   repository={'full_name':m.REPO}, head_repository={'full_name':m.REPO}, status='completed', conclusion='success')
        job = dict(id=1, name='required', run_id=m.KIND_RUN, head_sha=m.BASE, status='completed', conclusion='success')
        return run, [job]

    def check(self, run, jobs):
        return m.verified_jobs(run, jobs, m.KIND_RUN, m.BASE, 'schedule', '.github/workflows/iacstack-kind-e2e.yml', {'required'})

    def test_actual_run_and_job_are_required(self):
        run, jobs = self.job_fixture()
        self.assertEqual(self.check(run,jobs)[0]['id'], 1)
        for field,value in [('event','workflow_dispatch'),('head_sha',m.PRODUCT),('conclusion','failure')]:
            bad=copy.deepcopy(run);bad[field]=value
            with self.assertRaises(ValueError):self.check(bad,jobs)
        for bad in ([], jobs+jobs, [dict(jobs[0],conclusion='skipped')], [dict(jobs[0],head_sha=m.PRODUCT)]):
            with self.assertRaises(ValueError):self.check(run,bad)


if __name__ == '__main__':
    unittest.main()

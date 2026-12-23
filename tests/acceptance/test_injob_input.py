# SPDX-License-Identifier: Apache-2.0
"""Offline input/receipt fixtures; no Docker, Kind or network calls."""
import copy
import importlib.util
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('input_helper', ROOT / '.github/ci/acceptance-input.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class InJob(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root/'workspace'; self.workspace.mkdir()
        self.bundle = self.root/'bundle'; self.bundle.mkdir()
        self.control = 'a'*40
        self.manifest = self.bundle/'manifest.json'
        self.manifest.write_text(json.dumps(dict(source_sha=m.PRODUCT,source_tree=m.TREE,version='v0.5.0')))
        (self.bundle/'payload').write_bytes(b'actual immutable bytes')
        self.files = self.root/'files.json'
        rows=[]
        for p in sorted(self.bundle.iterdir()):
            rows.append(dict(path=p.name,size=p.stat().st_size,sha256=m.sha(p)))
            p.chmod(0o444)
        self.files.write_text(json.dumps(dict(schema=1,files=rows)))
        self.proof = self.root/'producer-binding.json'
        self.binding = dict(schema=1,product_sha=m.PRODUCT,product_tree=m.TREE,version='v0.5.0',repository=m.REPO,
            control_plane_sha=self.control,workflow_ref=m.WORKFLOW_REF,run_id='123',run_attempt='1',job='verified_package',
            manifest_sha256=m.sha(self.manifest),files_manifest='files.json',files_manifest_sha256=m.sha(self.files))
        self.proof.write_text(json.dumps(self.binding))
        event=self.root/'event.json';event.write_text('{"inputs":{"operation":"qualify"}}')
        self.env=dict(ACCEPTANCE_INPUT_MODE='producer-in-job',GITHUB_ACTIONS='true',GITHUB_REPOSITORY=m.REPO,
            GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REF='refs/heads/main',GITHUB_WORKFLOW_REF=m.WORKFLOW_REF,
            GITHUB_JOB='verified_package',GITHUB_RUN_ID='123',GITHUB_RUN_ATTEMPT='1',GITHUB_WORKFLOW_SHA=self.control,
            GITHUB_SHA=self.control,GITHUB_WORKSPACE=str(self.workspace),GITHUB_EVENT_PATH=str(event),
            CANDIDATE_SHA=m.PRODUCT,VERSION='v0.5.0',RUNNER_TEMP=str(self.root),LOCAL_BUNDLE=str(self.bundle),
            LOCAL_BUNDLE_PROOF=str(self.proof),ACCEPTED_MANIFEST_SHA256=m.sha(self.manifest),
            ACCEPTANCE_RESULT_PATH=str(self.root/'result.json'),ENGINE='terraform',MODE='upgrade')
        self.actual=dict(id=123,run_attempt=1,repository={'full_name':m.REPO},head_repository={'full_name':m.REPO},
            head_sha=self.control,head_branch='main',event='workflow_dispatch',path=m.WORKFLOW,
            status='in_progress',conclusion=None)
        def git(root,ref):
            if root == ROOT:return self.control
            return m.TREE if ref.endswith('{tree}') else m.PRODUCT
        self.mock_git=mock.patch.object(m,'git',side_effect=git);self.mock_git.start()

    def tearDown(self):
        self.mock_git.stop()
        for p in self.bundle.iterdir():p.chmod(0o644)
        self.tmp.cleanup()

    def validate(self,env=None,actual=None):
        return m.validate(env or self.env,lambda _:actual or self.actual)

    def test_actual_active_producer_and_complete_readonly_bundle(self):
        result=self.validate()
        self.assertEqual(result['candidateSHA'],m.PRODUCT)
        self.assertEqual(result['currentWorkflowRunID'],'123')
        self.assertEqual(result['job'],result['currentWorkflowJob'])
        self.assertEqual(result['job'],'verified_package')
        self.assertFalse((self.root/'result.json').exists())

    def test_injob_baseline_uses_physical_tools_checkout(self):
        script=(ROOT/'.github/ci/accept-packaged-candidate.sh').read_text()
        start=script.index('baseline=')
        end=script.index('if [[ "$input_mode" == producer-in-job ]]; then\n  export BUNDLE',start)
        env=dict(os.environ,GITHUB_WORKSPACE=str(self.workspace),input_mode='producer-in-job',
                 input_helper=str(ROOT/'.github/ci/acceptance-input.py'))
        result=subprocess.run(['bash','-c','set -euo pipefail\n'+script[start:end]],env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_injob_uses_control_bundle_helper_and_preserves_source_root(self):
        script=(ROOT/'.github/ci/accept-packaged-candidate.sh').read_text()
        for operation in ('load-local','check'):
            legacy='bash .github/ci/release-bundle.sh '+operation
            middle=script.index(legacy)
            start=script.rfind('if [[ "$input_mode" == producer-in-job ]]; then',0,middle)
            end=script.index('\nfi',middle)+3
            block=script[start:end]
            for mode in ('external','producer-in-job'):
                env=dict(os.environ,input_mode=mode,input_helper=str(ROOT/'.github/ci/acceptance-input.py'),SOURCE_ROOT='/fixed-product')
                stub='bash() { printf "%s|%s|%s" "$1" "$2" "$SOURCE_ROOT"; }\n'
                result=subprocess.run(['bash','-c','set -euo pipefail\n'+stub+block],env=env,capture_output=True,text=True)
                expected=str(ROOT/'.github/ci/release-bundle.sh') if mode=='producer-in-job' else '.github/ci/release-bundle.sh'
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(result.stdout,expected+'|'+operation+'|/fixed-product')

    def test_forged_workflow_or_token_refused(self):
        for key,value in [('GITHUB_REF','refs/pull/1/merge'),('GITHUB_WORKFLOW_REF',m.WORKFLOW_REF.replace('main','other')),
                          ('GITHUB_JOB','untrusted'),('GITHUB_SHA','b'*40),('GH_TOKEN','synthetic'),('GITHUB_TOKEN','synthetic')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):self.validate(dict(self.env,**{key:value}))

    def test_completed_success_is_not_current_producer(self):
        for updates in [dict(status='completed',conclusion='success'),dict(head_sha='b'*40),dict(run_attempt=2),dict(head_branch='other')]:
            with self.assertRaises(ValueError):self.validate(actual=dict(self.actual,**updates))

    def test_wrong_binding_manifest_or_file_refused(self):
        for updates in [dict(product_sha='b'*40),dict(run_id='456'),dict(manifest_sha256='0'*64)]:
            self.proof.write_text(json.dumps(dict(self.binding,**updates)))
            with self.assertRaises(ValueError):self.validate()
        self.proof.write_text(json.dumps(self.binding))
        payload=self.bundle/'payload';payload.chmod(0o644)
        with self.assertRaises(ValueError):self.validate()
        payload.write_bytes(b'tampered');payload.chmod(0o444)
        with self.assertRaises(ValueError):self.validate()

    def test_unlisted_payload_and_unsafe_result_refused(self):
        extra=self.bundle/'extra';extra.write_text('unlisted');extra.chmod(0o444)
        with self.assertRaises(ValueError):self.validate()
        extra.chmod(0o644);extra.unlink()
        with self.assertRaises(ValueError):self.validate(dict(self.env,ACCEPTANCE_RESULT_PATH=str(self.bundle/'receipt.json')))

    def test_receipt_requires_assertions_and_cleanup_and_native_zero(self):
        binding=self.validate()
        for code,assertions,cleanup in [(0,True,True),(1,True,True),(0,False,True),(0,True,False)]:
            path=self.root/'result.json'
            m.receipt(binding,code,assertions,cleanup,self.env)
            data=json.loads(path.read_text())
            self.assertEqual(data['status'],'PASS' if code==0 and assertions and cleanup else 'FAIL')
            with self.assertRaises(FileExistsError):m.receipt(binding,code,assertions,cleanup,self.env)
            path.unlink()


if __name__ == '__main__':
    unittest.main()

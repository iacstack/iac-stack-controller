#!/usr/bin/env python3
"""Offline negative tests for scoped source rights and trusted-main artifact review."""
# SPDX-License-Identifier: Apache-2.0
import base64
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
import subprocess
from unittest.mock import Mock,patch

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[2]


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    item=importlib.util.module_from_spec(spec);spec.loader.exec_module(item)
    return item


G=load(ROOT/'scripts/check-license.py','license_gate')
S=load(ROOT/'.github/ci/release-source.py','source_publisher')


class ArtifactReview(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name);self.source=base/'source';self.bundle=base/'bundle';self.bundle.mkdir()
        self.policy=json.loads((ROOT/G.POLICY).read_bytes())
        review=json.loads((ROOT/'licensing/release-review.json').read_bytes())
        files=set(review['preservedFiles'])|{'LICENSE','NOTICE','THIRD_PARTY_NOTICES.md','go.mod','go.sum',
            'docs/licensing.md','website/package-lock.json','licensing/release-review.json','licensing/go-modules.json',
            'licensing/frontend-components.json','licensing/upstream-source-index.json','scripts/collect-licenses.sh',
            'scripts/package-corresponding-source.sh','charts/iacstack-controller/LICENSE'}
        for name in files:
            target=self.source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
        self.control='b'*40;self.main='c'*40;self.run='17';self.attempt='2'
        self.env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':G.REPOSITORY,'GITHUB_RUN_ID':self.run,
                  'GITHUB_RUN_ATTEMPT':self.attempt,'GITHUB_WORKFLOW_SHA':self.control}
        self.run_api={'event':'workflow_dispatch','head_branch':'main','head_sha':self.control,
            'path':self.policy['workflowPath'],'repository':{'full_name':G.REPOSITORY},
            'head_repository':{'full_name':G.REPOSITORY},'run_attempt':2}
        self.main_bytes=None
        self.manifest={'source_sha':self.policy['candidateSHA'],'source_tree':self.policy['candidateTree'],'version':'v0.5.0',
            'source_archive':'synthetic_source.tar.gz','source_archive_sha256':'a'*64,'source_oci_digest':'sha256:'+'b'*64,
            'upstream_sources':{'sha256':'d'*64},'digests':{key:'sha256:'+'e'*64 for key in ('controller','runner-opentofu','runner-terraform','chart')}}
        (self.bundle/'manifest.json').write_text(json.dumps(self.manifest))
        self.verifier=Mock()
        self.verifier.load_index.return_value=(b'synthetic',{})
        self.verifier.bundle_file.side_effect=lambda root,name: root/name
        self.patches=[patch.object(G,'ROOT',self.source),patch.object(G,'CONTROL_ROOT',ROOT),patch.object(G,'clean'),
            patch.object(G,'git',side_effect=self.git),patch.object(G,'gh',side_effect=self.gh),
            patch.object(G,'load_verifier',return_value=self.verifier),patch.object(G,'paired_source_check'),patch.dict(G.os.environ,self.env)]
        for item in self.patches:
            item.start();self.addCleanup(item.stop)

    def git(self,root,*args):
        if args==('status','--porcelain'):
            return ''
        if root==self.source:
            return self.policy['candidateSHA'] if args[-1]=='HEAD' else self.policy['candidateTree']
        return self.control

    def gh(self,path):
        if path=='actions/runs/'+self.run:
            return self.run_api
        if path=='git/ref/heads/main':
            return {'object':{'sha':self.main}}
        if path=='compare/'+self.control+'...'+self.main:
            return {'status':'ahead'}
        name='licensing/artifact-reviews/v0.5.0-'+self.run+'.json'
        if path=='contents/'+name+'?ref='+self.main:
            return {'type':'file','path':name,'encoding':'base64','content':base64.b64encode(self.main_bytes or b'not approved').decode()}
        raise AssertionError('Unexpected API path '+path)

    def source_phase(self):
        return G.scoped_inputs(self.bundle,G.legal_inputs())[-1]

    def save(self,name,value):
        path=self.bundle/name;path.write_text(json.dumps(value,sort_keys=True))
        return {'file':name,'sha256':G.sha(path)}

    def completed(self):
        identity=self.source_phase()
        acceptance=dict(identity,schema=1,status='PASS',checks={key:{'status':'PASS'} for key in (*G.ACCEPTANCE,'security')},acceptanceReceipts={})
        for key,(engine,mode) in G.ACCEPTANCE.items():
            receipt={'schema':1,'status':'PASS','engine':engine,'mode':mode,'candidateSHA':identity['candidateSHA'],
                'sourceTree':identity['candidateTree'],'bundleManifestSHA256':identity['bundleManifestSHA256'],
                'controlPlaneSHA':identity['workflowSHA'],'currentWorkflowRunID':identity['runID'],
                'currentWorkflowRunAttempt':identity['runAttempt'],'job':'verified_package',
                'assertionsComplete':True,'cleanupComplete':True,'nativeExit':0}
            acceptance['acceptanceReceipts'][key]=self.save(key+'.json',receipt)
        security=dict(identity,schema=1,status='PASS',scanner={'name':'trivy','version':'0.76.2',
            'archiveSHA256':G.TRIVY_ARCHIVE,'binarySHA256':'f'*64},images={'controller':{
                'digest':self.manifest['digests']['controller'],'reportSHA256':'1'*64,'status':'PASS','critical':0,'highFixable':0}})
        acceptance['securityReceipt']=self.save('release-security.json',security)
        qualification={'schema':1,'profile':'v050-fixed-kind-correspondence','candidate':{'source_sha':identity['candidateSHA'],
            'source_tree':identity['candidateTree'],'core_run_id':'51365117683','core_conclusion':'success',
            'core_jobs':[{'id':i+1,'name':'synthetic-core-'+str(i),'conclusion':'success'} for i in range(7)]},'limitations':{
                'fresh_same_bundle_four_cases_required':True,'not_release_approval':True}}
        qualification['baseline']={'run_id':'51326138605','source_sha':'5621d636c124acf473c1e263625ad9ef666428da',
            'event':'schedule','branch':'main','workflow_path':'.github/workflows/iacstack-kind-e2e.yml','conclusion':'success',
            'kind_jobs':[{'id':i+1,'name':name,'conclusion':'success'} for i,name in enumerate(sorted(
                'Kind / '+engine+' / '+group for engine in ('terraform','tofu') for group in (
                    'governance','independent','lifecycle','recovery','active-execution','adoption')))]}
        inputs=[{'path':'synthetic-unit-only.go','sha256':'2'*64}]
        qualification['program_inputs']={'files':inputs,'sha256':hashlib.sha256(json.dumps(inputs,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
        qualification['dockerfile']={'labels_only':True}
        acceptance['qualificationReceipt']=self.save('source-correspondence.json',qualification)
        self.save('release-acceptance.json',acceptance)
        self.save('source-publication-proof.json',dict(identity,schema=1,status='PASS',anonymousRead=True,
            reference='ghcr.io/iacstack/iacstack-controller@'+identity['sourceOCIDigest']))
        expected=G.artifact_inputs(self.bundle,self.manifest,identity)
        review=dict(identity,**expected,schema=1,status='approved',unresolved=[])
        path=self.bundle/'external-review.json';path.write_text(json.dumps(review,sort_keys=True))
        self.main_bytes=path.read_bytes()
        return identity,expected,path,acceptance

    def test_source_only_is_narrow_and_requires_all_normal_source_checks(self):
        identity=self.source_phase()
        self.assertEqual(identity['candidateSHA'],self.policy['candidateSHA'])
        self.assertFalse(self.policy['nonSourcePublicationAuthorized'])
        self.verifier.check_record.assert_called_once()
        self.verifier.check_payload.assert_called_once()
        self.verifier.check_chart.assert_called_once()
        self.assertEqual(G.legal_inputs()['status'],'blocked')
        self.assertFalse((self.bundle/'source-publication-proof.json').exists())

    def test_argument_mixes_never_turn_digest_or_incomplete_scope_into_release_success(self):
        for args in (['--release','--review-input-digest'],['--source-only'],['--release','--bundle',str(self.bundle)],
                     ['--release','--source-only'],['--release','--artifact-review','missing.json'],
                     ['--release','--source-only','--artifact-review','missing.json']):
            with patch.object(sys,'argv',['check-license.py',*args]),self.subTest(args=args),self.assertRaises(SystemExit):
                G.main()

    def test_unknown_rights_changed_terms_or_source_index_still_block_source_only(self):
        for name in ('licensing/release-review.json','LICENSES/terraform-1.17.2.txt','licensing/upstream-source-index.json'):
            path=self.source/name;original=path.read_bytes();path.write_bytes(original+b'\nchanged')
            with self.subTest(name=name),self.assertRaises((ValueError,json.JSONDecodeError)):
                self.source_phase()
            path.write_bytes(original)

    def test_source_only_rejects_foreign_workflow_branch_repo_and_attempt(self):
        for key,value in (('event','push'),('head_branch','test/release-homologation'),('head_sha','d'*40),('run_attempt',1),
                           ('path','.github/workflows/other.yml'),('head_repository',{'full_name':'fork/repo'})):
            original=self.run_api[key];self.run_api[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.source_phase()
            self.run_api[key]=original

    def test_source_only_never_accepts_missing_actual_normal_receipt_or_corrupt_payload(self):
        for method in ('check_record','check_payload','check_chart'):
            with patch.object(self.verifier,method,side_effect=ValueError('actual check failed')),self.assertRaises(ValueError):
                self.source_phase()

    def test_full_only_accepts_exact_actual_evidence_and_current_main_bytes(self):
        identity,expected,path,_=self.completed()
        self.assertEqual(G.trusted_review(path,identity,expected),self.main)

    def test_local_approved_file_is_insufficient_and_pending_or_stale_refuses(self):
        identity,expected,path,_=self.completed()
        self.main_bytes=b'{"status":"pending"}'
        with self.assertRaisesRegex(ValueError,'exact current-main'):
            G.trusted_review(path,identity,expected)
        for field,value in (('status','pending'),('runID','18'),('runAttempt','3'),('candidateSHA','d'*40),
                            ('bundleManifestSHA256','d'*64),('sourceProofSHA256','d'*64),('unresolved',['unknown'])):
            record=dict(identity,**expected,schema=1,status='approved',unresolved=[]);record[field]=value
            path.write_text(json.dumps(record));self.main_bytes=path.read_bytes()
            with self.subTest(field=field),self.assertRaises(ValueError):
                G.trusted_review(path,identity,expected)

    def test_failed_native_assertions_cleanup_uid_or_receipt_tamper_refuses(self):
        identity,expected,path,acceptance=self.completed()
        key='terraformUpgradeRollback';entry=acceptance['acceptanceReceipts'][key];receipt=G.read(self.bundle/entry['file'])
        for field,value in (('nativeExit',1),('nativeExit',True),('assertionsComplete',False),('cleanupComplete',False),
                            ('currentWorkflowRunAttempt','1'),('controlPlaneSHA','d'*40)):
            changed=dict(receipt);changed[field]=value
            acceptance['acceptanceReceipts'][key]=self.save(entry['file'],changed)
            self.save('release-acceptance.json',acceptance)
            with self.subTest(field=field),self.assertRaises(ValueError):
                G.artifact_inputs(self.bundle,self.manifest,identity)
        acceptance['acceptanceReceipts'][key]=entry
        self.save('release-acceptance.json',acceptance)
        (self.bundle/entry['file']).write_text('{}')
        with self.assertRaises(ValueError):
            G.artifact_inputs(self.bundle,self.manifest,identity)

    def test_source_unknown_or_security_vulnerable_or_wrong_target_refuses(self):
        identity,expected,path,acceptance=self.completed()
        original=G.read(self.bundle/'source-publication-proof.json')
        for field,value in (('anonymousRead',False),('sourceOCIDigest','sha256:'+'d'*64),('runAttempt','1')):
            changed=dict(original);changed[field]=value;self.save('source-publication-proof.json',changed)
            with self.subTest(field=field),self.assertRaises(ValueError):
                G.artifact_inputs(self.bundle,self.manifest,identity)
        self.save('source-publication-proof.json',original)
        security=G.read(self.bundle/'release-security.json')
        for field,value in (('critical',1),('highFixable',1),('digest','sha256:'+'d'*64)):
            changed=copy.deepcopy(security);changed['images']['controller'][field]=value
            acceptance['securityReceipt']=self.save('release-security.json',changed);self.save('release-acceptance.json',acceptance)
            with self.subTest(field=field),self.assertRaises(ValueError):
                G.artifact_inputs(self.bundle,self.manifest,identity)

    def test_missing_fourth_case_and_qualification_cannot_be_inferred(self):
        identity,expected,path,acceptance=self.completed()
        del acceptance['acceptanceReceipts']['opentofuUpgradeRollback'];self.save('release-acceptance.json',acceptance)
        with self.assertRaises(ValueError):
            G.artifact_inputs(self.bundle,self.manifest,identity)
        identity,expected,path,acceptance=self.completed()
        qualification=G.read(self.bundle/'source-correspondence.json')
        qualification['candidate']['source_sha']='d'*40
        acceptance['qualificationReceipt']=self.save('source-correspondence.json',qualification)
        self.save('release-acceptance.json',acceptance)
        with self.assertRaises(ValueError):
            G.artifact_inputs(self.bundle,self.manifest,identity)


class SourceOnlyPublisher(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.bundle=Path(self.temp.name)
        self.data={'source_sha':'a'*40,'source_tree':'b'*40,'version':'v0.5.0','source_archive_sha256':'c'*64,
                   'source_oci_digest':'sha256:'+'d'*64}
        self.gate={'schema':1,'status':'SOURCE_ONLY_AUTHORIZED','scope':'SOURCE_OCI_ONLY',
                   'candidateSHA':self.data['source_sha'],'candidateTree':self.data['source_tree'],
                   'version':self.data['version'],'sourceArchiveSHA256':self.data['source_archive_sha256'],
                   'sourceOCIDigest':self.data['source_oci_digest']}
        self.read={'reference':'ghcr.io/iacstack/iacstack-controller@'+self.data['source_oci_digest'],
                   'archive':'synthetic_source.tar.gz','sha256':self.data['source_archive_sha256']}

    def test_source_gate_and_exact_binding_precede_any_registry_copy(self):
        for gate in (dict(self.gate,status='pending'),dict(self.gate,sourceOCIDigest='sha256:'+'e'*64)):
            with patch.object(S.subprocess,'run',return_value=types.SimpleNamespace(stdout=json.dumps(gate).encode())), \
                 patch.object(S,'check',return_value=self.data),patch.object(S,'run_oras') as oras:
                with self.assertRaises(S.SourceBlocked):
                    S.publish(self.bundle,self.bundle/'manifest.json','iacstack',True)
                oras.assert_not_called()
        with patch.object(S.subprocess,'run',side_effect=subprocess.CalledProcessError(1,['gate'])),patch.object(S,'run_oras') as oras:
            with self.assertRaises(subprocess.CalledProcessError):
                S.publish(self.bundle,self.bundle/'manifest.json','iacstack',True)
            oras.assert_not_called()

    def test_proof_only_after_actual_anonymous_verifier_success(self):
        existing=types.SimpleNamespace(returncode=0,stdout=json.dumps({'digest':self.data['source_oci_digest']}).encode())
        configs=[]
        def command(args,**kwargs):
            if args[0]=='oras':
                configs.append(Path(args[args.index('--registry-config')+1]))
                self.assertEqual(kwargs['input'],b'synthetic-unit-token')
                self.assertTrue(configs[-1].exists())
            return types.SimpleNamespace(returncode=0,stdout=json.dumps(self.gate).encode())
        def anonymous(*args):
            self.assertTrue(configs)
            self.assertFalse(configs[-1].exists())
            return self.read
        with patch.dict(S.os.environ,{'GH_TOKEN':'synthetic-unit-token','GITHUB_ACTOR':'unit-fixture'}), \
             patch.object(S.subprocess,'run',side_effect=command) as gate, \
             patch.object(S,'check',return_value=self.data),patch.object(S,'run_oras',return_value=existing), \
             patch.object(S,'verify',side_effect=S.SourceBlocked('anonymous read failed')):
            with self.assertRaises(S.SourceBlocked):
                S.publish(self.bundle,self.bundle/'manifest.json','iacstack',True)
            self.assertFalse((self.bundle/'source-publication-proof.json').exists())
            self.assertIn('--source-only',gate.call_args_list[0].args[0])
            self.assertFalse(configs[-1].exists())
        with patch.dict(S.os.environ,{'GH_TOKEN':'synthetic-unit-token','GITHUB_ACTOR':'unit-fixture'}), \
             patch.object(S.subprocess,'run',side_effect=command), \
             patch.object(S,'check',return_value=self.data),patch.object(S,'run_oras',return_value=existing),patch.object(S,'verify',side_effect=anonymous):
            result=S.publish(self.bundle,self.bundle/'manifest.json','iacstack',True)
            self.assertEqual(result['status'],'PASS');self.assertTrue(result['anonymousRead'])
            self.assertEqual(result,json.loads((self.bundle/'source-publication-proof.json').read_bytes()))


if __name__=='__main__':
    unittest.main()

#!/usr/bin/env python3
"""Verify legal inputs and narrowly scoped, independently reviewed release gates."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode=True
CONTROL_ROOT=Path(__file__).resolve().parents[1]
ROOT=Path(os.environ.get('SOURCE_ROOT',CONTROL_ROOT)).resolve()
LICENSE_SHA256='cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'
POLICY='licensing/source-only-publication-policy.json'
REPOSITORY='iacstack/iac-stack-controller'
ACCEPTANCE={'terraformInstall':('terraform','install'), 'terraformUpgradeRollback':('terraform','upgrade'),
            'opentofuInstall':('tofu','install'), 'opentofuUpgradeRollback':('tofu','upgrade')}
TRIVY_ARCHIVE='bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf'


def require(ok,message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def read(path):
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=4*1024*1024,'Missing, linked or oversized review metadata')
    return json.loads(path.read_bytes())


def git(root,*args):
    return subprocess.check_output(['git',*args],cwd=root,text=True).strip()


def clean(root):
    subprocess.run([sys.executable,'-B',str(root/'scripts/check-source-inputs.py')],cwd=root,check=True)


def review_digest():
    clean(ROOT)
    names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).split(b'\0')
    files={n.decode():sha(ROOT/n.decode()) for n in names if n and n!=b'licensing/release-review.json'}
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def legal_inputs():
    require(sha(ROOT/'LICENSE')==LICENSE_SHA256,'Official Apache text changed')
    require('Apache-2.0' in (ROOT/'NOTICE').read_text(),'Current project licence notice differs')
    for file in ['THIRD_PARTY_NOTICES.md','LICENSES/Apache-2.0.txt','docs/licensing.md','scripts/collect-licenses.sh','scripts/package-corresponding-source.sh']:
        require((ROOT/file).is_file(),'Missing legal input: '+file)
    review=read(ROOT/'licensing/release-review.json')
    inventory=read(ROOT/'licensing/go-modules.json')
    for file,key in [('go.mod','goModSHA256'),('go.sum','goSumSHA256')]:
        require(sha(ROOT/file)==inventory[key],'Linked-module inventory is stale: '+file)
    frontend=read(ROOT/'licensing/frontend-components.json')
    require(sha(ROOT/'website/package-lock.json')==frontend['packageLockSHA256'],'Frontend inventory is stale')
    require(review['projectLicense']=='Apache-2.0' and review['status'] in ['blocked','approved'],'Invalid project review state')
    for file,expected in review['preservedFiles'].items():
        require(sha(ROOT/file)==expected,'Preserved third-party/history file changed: '+file)
    chart=ROOT/'charts/iacstack-controller'
    if chart.exists():
        require((chart/'LICENSE').read_bytes()==(ROOT/'LICENSE').read_bytes(),'Chart licence differs')
    return review


def gh(path):
    raw=subprocess.check_output(['gh','api','repos/'+REPOSITORY+'/'+path],stderr=subprocess.DEVNULL,timeout=45)
    require(len(raw)<=6*1024*1024,'Oversized GitHub response')
    return json.loads(raw)


def number(value):
    require(type(value) in (str,int) and re.fullmatch('[1-9][0-9]*',str(value)),'Invalid workflow run identity')
    return str(value)


def workflow_identity(policy):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY,'Scoped publication requires the protected GitHub workflow')
    run=number(os.environ.get('GITHUB_RUN_ID','')); attempt=number(os.environ.get('GITHUB_RUN_ATTEMPT',''))
    control=git(CONTROL_ROOT,'rev-parse','HEAD')
    require(re.fullmatch('[a-f0-9]{40}',control) and os.environ.get('GITHUB_WORKFLOW_SHA')==control,'Workflow/control-plane source differs')
    require(not git(CONTROL_ROOT,'status','--porcelain'),'Control-plane checkout changed')
    actual=gh('actions/runs/'+run)
    require(actual['event']=='workflow_dispatch' and actual['head_branch']=='main' and actual['head_sha']==control
            and actual['path'].split('@')[0]==policy['workflowPath']
            and actual['repository']['full_name']==REPOSITORY and actual['head_repository']['full_name']==REPOSITORY
            and number(actual['run_attempt'])==attempt,'Foreign, stale or untrusted workflow run')
    return dict(workflowSHA=control,runID=run,runAttempt=attempt)


def approved_producer_identity(policy,manifest,current,producer_run,producer_attempt):
    # Execution identity is current main. Evidence identity remains the original
    # successful producer; neither the manifest nor its approved receipts change.
    original,attempt=number(producer_run),number(producer_attempt)
    require(original!=current['runID'] and os.environ.get('GITHUB_JOB')=='promote_verified'
            and os.environ.get('IACSTACK_PROMOTION_MODE')=='approved-producer'
            and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
            and os.environ.get('GITHUB_REF')=='refs/heads/main'
            and os.environ.get('GITHUB_WORKFLOW_REF')==REPOSITORY+'/'+policy['workflowPath']+'@refs/heads/main',
            'Original producer is permitted only in the explicit current-main promotion job')
    event=read(os.environ['GITHUB_EVENT_PATH'])
    inputs=event.get('inputs',{})
    require(inputs.get('operation')=='promote-verified' and inputs.get('version')==policy['version']
            and inputs.get('evidence_run_id')==original and inputs.get('producer_run_attempt')==attempt
            and inputs.get('accepted_manifest_sha256')==os.environ.get('ACCEPTED_MANIFEST_SHA256')
            and re.fullmatch('[a-f0-9]{64}',os.environ.get('ACCEPTED_MANIFEST_SHA256','')),
            'Explicit original producer/attempt/manifest dispatch inputs are required')
    actual=gh('actions/runs/'+current['runID'])
    require(number(actual['id'])==current['runID'] and actual['status']=='in_progress' and actual['conclusion'] is None,
            'Current promotion execution is not the live main workflow')
    run=gh('actions/runs/'+original)
    require(number(run['id'])==original and number(run['run_attempt'])==attempt and run['event']=='workflow_dispatch'
            and run['head_branch']=='main' and run['path'].split('@')[0]==policy['workflowPath']
            and run['repository']['full_name']==REPOSITORY and run['head_repository']['full_name']==REPOSITORY
            and run['status']=='completed' and run['conclusion'] in ('success','failure')
            and re.fullmatch('[a-f0-9]{40}',run['head_sha']) and manifest.get('control_plane_sha')==run['head_sha'],
            'Original producer source/run is stale, foreign or incomplete')
    comparison=gh('compare/'+run['head_sha']+'...'+current['workflowSHA'])
    require(comparison['status'] in ('ahead','identical'),'Original producer is outside current trusted main ancestry')
    page=gh('actions/runs/'+original+'/jobs?per_page=100&filter=latest')
    jobs=page['jobs']
    require(page['total_count']==len(jobs) and 0<len(jobs)<=100
            and all(number(job['run_attempt'])==attempt and job['status']=='completed' for job in jobs),
            'Original job list is incomplete, stale or still active')
    producers=[job for job in jobs if job['name']=='Build, verify and publish approved source']
    require(len(producers)==1 and producers[0]['conclusion']=='success','Original artifact producer did not succeed')
    unsuccessful=[job for job in jobs if job['conclusion'] not in ('success','skipped')]
    if run['conclusion']=='failure':
        require(len(unsuccessful)==1 and unsuccessful[0]['name']=='Promote verified OCI bundle to GHCR'
                and unsuccessful[0]['conclusion']=='failure','Original run failed outside the known promotion job')
    else:
        require(not unsuccessful,'Successful original workflow has unknown/failed jobs')
    page=gh('actions/runs/'+original+'/artifacts?per_page=100')
    artifacts=page['artifacts']
    require(page['total_count']==len(artifacts) and len(artifacts)<=100,'Original artifact list is incomplete')
    named=[item for item in artifacts if item['name']=='release-candidate-bundle-'+attempt]
    require(len(named)==1 and named[0]['expired'] is False
            and number(named[0]['workflow_run']['id'])==original
            and named[0]['workflow_run']['head_sha']==run['head_sha'],
            'Approved producer artifact is absent, expired, ambiguous or from another source')
    return dict(workflowSHA=run['head_sha'],runID=original,runAttempt=attempt)


def load_verifier():
    sys.path.insert(0,str(ROOT/'scripts'))
    spec=importlib.util.spec_from_file_location('scoped_upstream_verifier',ROOT/'scripts/verify-upstream-source-artifacts.py')
    item=importlib.util.module_from_spec(spec); spec.loader.exec_module(item)
    return item


def paired_source_check(bundle):
    spec=importlib.util.spec_from_file_location('scoped_paired_source',CONTROL_ROOT/'.github/ci/release-source.py')
    item=importlib.util.module_from_spec(spec); spec.loader.exec_module(item)
    item.check(bundle,bundle/'manifest.json')


def scoped_inputs(bundle,review,producer=None):
    policy=read(CONTROL_ROOT/POLICY)
    require(policy['schema']==1 and policy['authorization']=='source-oci-only'
            and policy['nonSourcePublicationAuthorized'] is False
            and policy['sourceRepository']=='ghcr.io/iacstack/iacstack-controller'
            and policy['sourceTag']=='source-'+policy['version'],'No scoped source-only rights authorization')
    clean(ROOT)
    require(git(ROOT,'rev-parse','HEAD')==policy['candidateSHA'] and git(ROOT,'rev-parse','HEAD^{tree}')==policy['candidateTree'],
            'Source-only policy does not cover this candidate')
    require(sha(ROOT/'licensing/release-review.json')==policy['releaseReviewSHA256']
            and review['status']=='blocked' and review['unresolved']==policy['deferredEngineeringItems'],
            'Unknown rights/distribution condition or changed original review')
    attestation=review['recordedAttestations']['terraformIntendedDistribution']
    require(attestation['statement']==policy['terraformDistributionStatement'] and attestation['termsSHA256']==policy['terraformTermsSHA256']
            and sha(ROOT/attestation['termsFile'])==policy['terraformTermsSHA256'],'Terraform terms/distribution model differs')
    require(sha(ROOT/'licensing/upstream-source-index.json')==policy['sourceIndexSHA256'],'Source index differs from scoped authorization')
    identity=workflow_identity(policy)
    bundle=Path(bundle).resolve()
    require(bundle.is_dir() and not bundle.is_relative_to(ROOT),'Bundle must be outside immutable candidate source')
    manifest=read(bundle/'manifest.json')
    require(manifest['source_sha']==policy['candidateSHA'] and manifest['source_tree']==policy['candidateTree']
            and manifest['version']==policy['version'],'Bundle is outside scoped source authorization')
    if producer is not None:
        require(sha(bundle/'manifest.json')==os.environ.get('ACCEPTED_MANIFEST_SHA256'),'Accepted original manifest hash differs')
        identity=approved_producer_identity(policy,manifest,identity,*producer)
    # This validates the normal post-package actual-image receipt, not an
    # alternate/private adapter receipt. It also checks the physical originals.
    verifier=load_verifier()
    verifier.check_record(bundle,ROOT)
    raw,index=verifier.load_index(ROOT)
    verifier.check_payload(verifier.bundle_file(bundle,manifest['source_archive']),raw,index)
    verifier.check_chart(bundle,manifest,ROOT)
    paired_source_check(bundle)
    return bundle,manifest,policy,dict(identity,candidateSHA=policy['candidateSHA'],candidateTree=policy['candidateTree'],
        version=policy['version'],bundleManifestSHA256=sha(bundle/'manifest.json'),sourceIndexSHA256=policy['sourceIndexSHA256'],
        sourceArchiveSHA256=manifest['source_archive_sha256'],sourceOCIDigest=manifest['source_oci_digest'],
        sourceOnlyPolicySHA256=sha(CONTROL_ROOT/POLICY))


def bound_record(bundle,entry):
    name=entry.get('file','')
    require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]*',name) and re.fullmatch('[a-f0-9]{64}',entry.get('sha256','')),'Invalid receipt name/hash')
    path=bundle/name
    data=read(path)
    require(sha(path)==entry['sha256'],'Missing or altered local receipt')
    return data


def check_identity(data,identity):
    for key in ('candidateSHA','candidateTree','workflowSHA','bundleManifestSHA256'):
        require(data.get(key)==identity[key],'Receipt identity differs: '+key)
    for key in ('runID','runAttempt'):
        require(number(data.get(key,''))==identity[key],'Receipt run differs: '+key)


def artifact_inputs(bundle,manifest,identity):
    acceptance=read(bundle/'release-acceptance.json')
    require(acceptance.get('schema')==1 and acceptance.get('status')=='PASS','Acceptance is not complete')
    check_identity(acceptance,identity)
    require(set(acceptance['checks'])==set(ACCEPTANCE)|{'security'}
            and all(acceptance['checks'][key].get('status')=='PASS' for key in acceptance['checks']),'Required acceptance/security check failed or missing')
    require(set(acceptance['acceptanceReceipts'])==set(ACCEPTANCE),'Exactly four actual acceptance receipts are required')
    for key,(engine,mode) in ACCEPTANCE.items():
        receipt=bound_record(bundle,acceptance['acceptanceReceipts'][key])
        require(receipt['schema']==1 and receipt['status']=='PASS' and receipt['engine']==engine and receipt['mode']==mode
                and receipt['assertionsComplete'] is True and receipt['cleanupComplete'] is True
                and type(receipt['nativeExit']) is int and receipt['nativeExit']==0,'Acceptance assertion/native/cleanup failure')
        require(receipt['candidateSHA']==identity['candidateSHA'] and receipt['sourceTree']==identity['candidateTree']
                and receipt['bundleManifestSHA256']==identity['bundleManifestSHA256'] and receipt['controlPlaneSHA']==identity['workflowSHA']
                and number(receipt['currentWorkflowRunID'])==identity['runID'] and number(receipt['currentWorkflowRunAttempt'])==identity['runAttempt']
                and receipt['job']=='verified_package','Acceptance receipt source/workflow differs')
    security=bound_record(bundle,acceptance['securityReceipt'])
    require(security['schema']==1 and security['status']=='PASS','Security receipt missing/failed')
    check_identity(security,identity)
    scanner=security['scanner']
    require(scanner['name']=='trivy' and scanner['version']=='0.76.2' and scanner['archiveSHA256']==TRIVY_ARCHIVE
            and re.fullmatch('[a-f0-9]{64}',scanner['binarySHA256']),'Security scanner provenance differs')
    require(set(security['images'])=={'controller'},'The pinned full-441 controller security profile is required')
    for target,row in security['images'].items():
        require(row['digest']==manifest['digests'][target] and row['status']=='PASS' and re.fullmatch('[a-f0-9]{64}',row['reportSHA256'])
                and type(row['critical']) is int and row['critical']==0 and type(row['highFixable']) is int and row['highFixable']==0,
                'Security target, scanner result or vulnerability gate failed')
    proof=read(bundle/'source-publication-proof.json')
    require(proof.get('schema')==1 and proof.get('status')=='PASS' and proof.get('anonymousRead') is True,'Anonymous source read has not succeeded')
    check_identity(proof,identity)
    for key in ('version','sourceIndexSHA256','sourceArchiveSHA256','sourceOCIDigest','sourceOnlyPolicySHA256'):
        require(proof.get(key)==identity[key],'Anonymous source proof differs: '+key)
    require(proof.get('reference')=='ghcr.io/iacstack/iacstack-controller@'+identity['sourceOCIDigest'],'Unexpected public source reference')
    qualification=bound_record(bundle,acceptance['qualificationReceipt'])
    require(qualification['schema']==1 and qualification['profile']=='v050-fixed-kind-correspondence'
            and qualification['candidate']['source_sha']==identity['candidateSHA'] and qualification['candidate']['source_tree']==identity['candidateTree']
            and number(qualification['candidate']['core_run_id'])=='51365117683'
            and qualification['limitations']['fresh_same_bundle_four_cases_required'] is True
            and qualification['limitations']['not_release_approval'] is True,'Qualification correspondence is missing or outside pinned scope')
    baseline=qualification['baseline']; candidate=qualification['candidate']
    kind_names={'Kind / '+engine+' / '+group for engine in ('terraform','tofu')
                for group in ('governance','independent','lifecycle','recovery','active-execution','adoption')}
    require(number(baseline['run_id'])=='51326138605' and baseline['source_sha']=='5621d636c124acf473c1e263625ad9ef666428da'
            and baseline['event']=='schedule' and baseline['branch']=='main'
            and baseline['workflow_path']=='.github/workflows/iacstack-kind-e2e.yml' and baseline['conclusion']=='success'
            and len(baseline['kind_jobs'])==12 and {x['name'] for x in baseline['kind_jobs']}==kind_names
            and all(x['conclusion']=='success' and type(x['id']) is int and x['id']>0 for x in baseline['kind_jobs'])
            and candidate['core_conclusion']=='success' and len(candidate['core_jobs'])==7
            and len({x['id'] for x in candidate['core_jobs']})==7
            and all(x['conclusion']=='success' and type(x['id']) is int and x['id']>0 for x in candidate['core_jobs']),
            'Pinned baseline/core qualification is incomplete or failed')
    program=qualification['program_inputs']
    require(program['files'] and len({x['path'] for x in program['files']})==len(program['files'])
            and all(re.fullmatch('[a-f0-9]{64}',x['sha256']) for x in program['files'])
            and hashlib.sha256(json.dumps(program['files'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==program['sha256']
            and qualification['dockerfile']['labels_only'] is True,'Qualification program-input/Dockerfile correspondence differs')
    return dict(acceptanceSHA256=sha(bundle/'release-acceptance.json'),securitySHA256=acceptance['securityReceipt']['sha256'],
        sourceProofSHA256=sha(bundle/'source-publication-proof.json'),upstreamVerificationSHA256=manifest['upstream_sources']['sha256'],
        qualificationSHA256=acceptance['qualificationReceipt']['sha256'],digests=manifest['digests'])


def trusted_review(path,identity,expected):
    local=read(path)
    require(local.get('schema')==1 and local.get('status')=='approved' and local.get('unresolved')==[],
            'Artifact review is pending, unknown or unresolved')
    for key,value in {**identity,**expected}.items():
        actual=number(local.get(key,'')) if key in ('runID','runAttempt') else local.get(key)
        require(actual==value,'Artifact review does not bind current proof: '+key)
    main=gh('git/ref/heads/main')['object']['sha']
    require(re.fullmatch('[a-f0-9]{40}',main),'Invalid main identity')
    comparison=gh('compare/'+identity['workflowSHA']+'...'+main)
    require(comparison['status'] in ('ahead','identical'),'Review is not on trusted main lineage')
    name='licensing/artifact-reviews/'+identity['version']+'-'+identity['runID']+'.json'
    public=gh('contents/'+name+'?ref='+main)
    require(public.get('type')=='file' and public.get('encoding')=='base64' and public.get('path')==name,'Missing fixed-path main review')
    require(base64.b64decode(''.join(public['content'].split()),validate=True)==Path(path).read_bytes(),'Local approval is not the exact current-main attestation')
    return main


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',action='store_true');parser.add_argument('--review-input-digest',action='store_true')
    parser.add_argument('--source-only',action='store_true');parser.add_argument('--artifact-review',type=Path)
    parser.add_argument('--bundle',type=Path)
    parser.add_argument('--producer-run-id');parser.add_argument('--producer-run-attempt')
    args=parser.parse_args()
    try:
        producer=None
        if args.producer_run_id is not None or args.producer_run_attempt is not None:
            require(args.producer_run_id is not None and args.producer_run_attempt is not None
                    and args.release and args.artifact_review is not None and args.bundle is not None
                    and not args.source_only and not args.review_input_digest,
                    'Original producer flags require the full artifact-review gate only')
            producer=(number(args.producer_run_id),number(args.producer_run_attempt))
        if args.review_input_digest:
            require(not(args.release or args.source_only or args.artifact_review or args.bundle),'Digest mode does not authorize publication')
            print(review_digest());return
        require(not(args.source_only and args.artifact_review),'Choose source-only or full artifact review')
        require(not(args.source_only or args.artifact_review or args.bundle) or args.release,'Scoped gates require --release')
        require(not args.bundle or args.source_only or args.artifact_review,'Bundle verification requires an explicit scoped gate')
        review=legal_inputs()
        if args.release:
            clean(ROOT)
        if args.source_only or args.artifact_review:
            require(args.bundle is not None,'Scoped gates require the actual bundle')
            bundle,manifest,policy,identity=scoped_inputs(args.bundle,review,producer)
            if args.source_only:
                print(json.dumps(dict(identity,schema=1,status='SOURCE_ONLY_AUTHORIZED',scope='SOURCE_OCI_ONLY'),sort_keys=True));return
            expected=artifact_inputs(bundle,manifest,identity)
            main_sha=trusted_review(args.artifact_review,identity,expected)
            result=dict(identity,status='FULL_ARTIFACT_REVIEW_APPROVED',reviewMainSHA=main_sha)
            if producer is not None:
                result['promotionExecution']=dict(workflowSHA=os.environ['GITHUB_WORKFLOW_SHA'],
                    runID=number(os.environ['GITHUB_RUN_ID']),runAttempt=number(os.environ['GITHUB_RUN_ATTEMPT']))
            print(json.dumps(result,sort_keys=True));return
        if args.release and (review['status']!='approved' or review['unresolved']):
            raise ValueError('complete the artifact-specific rights, notices, source-availability and redistribution review in licensing/release-review.json')
        if args.release and review.get('reviewedInputsSHA256')!=review_digest():
            raise ValueError('approval does not bind the current tracked source/legal/build inputs; refresh the review input digest')
        print('PASS: Apache-2.0 text/scope and preserved licenses; release review '+review['status'])
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError,json.JSONDecodeError) as error:
        raise SystemExit('RELEASE BLOCKED: '+(str(error) if isinstance(error,ValueError) else type(error).__name__)) from None


if __name__=='__main__':
    main()

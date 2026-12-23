#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""v0.5.0 same-job private packaging evidence; no automatic approval."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time

REPO = 'iacstack/iac-stack-controller'
SOURCE = '441065d5efef9e6b9236f6c97954dec6258b4d0a'
TREE = '06bf0c333064b252bfa7a7a770dd098d4289749d'
VERSION = 'v0.5.0'
WORKFLOW = REPO + '/.github/workflows/release-candidate.yml@refs/heads/main'
TRIVY_ARCHIVE = 'bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf'
CASES = [('terraform', 'install', 'terraformInstall'), ('terraform', 'upgrade', 'terraformUpgradeRollback'),
         ('tofu', 'install', 'opentofuInstall'), ('tofu', 'upgrade', 'opentofuUpgradeRollback')]


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    path = Path(path)
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4 * 1024**2, 'Missing/linked/oversized metadata')
    return json.loads(path.read_bytes())


def write(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write('\n')


def run(args, **options):
    return subprocess.run(args, check=True, **options)


def context(job='verified_package'):
    need(os.environ.get('GITHUB_REPOSITORY') == REPO and os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
         and os.environ.get('GITHUB_REF') == 'refs/heads/main' and os.environ.get('GITHUB_WORKFLOW_REF') == WORKFLOW
         and os.environ.get('GITHUB_JOB') == job, 'Only the protected main manual workflow/job is supported')
    for key in ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT'):
        need(re.fullmatch('[1-9][0-9]*', os.environ.get(key, '')), 'Invalid workflow run identity')
    control = os.environ.get('GITHUB_WORKFLOW_SHA', '')
    need(re.fullmatch('[a-f0-9]{40}', control), 'Missing workflow source SHA')
    return dict(candidateSHA=SOURCE, candidateTree=TREE, workflowSHA=control,
                runID=os.environ['GITHUB_RUN_ID'], runAttempt=os.environ['GITHUB_RUN_ATTEMPT'])


def paths():
    temp = Path(os.environ['RUNNER_TEMP']).resolve()
    bundle, evidence = Path(os.environ['BUNDLE']), temp / 'release-evidence'
    need(bundle.is_dir() and not bundle.is_symlink() and bundle.resolve().is_relative_to(temp), 'Bundle must be private runner-temporary disk')
    evidence.mkdir(exist_ok=True)
    return bundle, evidence


def manifest(bundle):
    data = read(bundle / 'manifest.json')
    need(data['source_sha'] == SOURCE and data['source_tree'] == TREE and data['version'] == VERSION
         and data['kind_run_id'] == '51326138605'
         and data.get('control_plane_sha') == context()['workflowSHA'], 'Wrong frozen product/workflow or actual qualification run')
    return data


def common(bundle):
    return dict(schema=1, **context(), bundleManifestSHA256=sha(bundle / 'manifest.json'))


def bind():
    bundle, evidence = paths()
    manifest(bundle)
    rows = []
    for path in sorted(bundle.rglob('*')):
        need(not path.is_symlink(), 'Linked bundle input')
        if path.is_file():
            rows.append(dict(path=path.relative_to(bundle).as_posix(), size=path.stat().st_size, sha256=sha(path)))
            path.chmod(path.stat().st_mode & 0o555)
    need(rows, 'Empty bundle')
    files = evidence / 'producer-files.json'
    write(files, dict(schema=1, files=rows))
    files.chmod(0o444)
    ctx = context()
    write(evidence / 'producer-binding.json', dict(schema=1, product_sha=SOURCE, product_tree=TREE, version=VERSION,
          control_plane_sha=ctx['workflowSHA'], repository=REPO, workflow_ref=WORKFLOW,
          run_id=ctx['runID'], run_attempt=ctx['runAttempt'], job='verified_package',
          manifest_sha256=sha(bundle / 'manifest.json'), files_manifest=files.name, files_manifest_sha256=sha(files)))
    (evidence / 'producer-binding.json').chmod(0o444)


def scan(trivy, archive):
    bundle, evidence = paths()
    data = manifest(bundle)
    need(sha(archive) == TRIVY_ARCHIVE, 'Trivy release archive differs from the existing verified pin')
    version = subprocess.check_output([str(trivy), '--version'], text=True)
    need(re.search(r'^Version:\s+0\.76\.2$', version, re.M), 'Unexpected scanner version')
    layout = bundle / 'controller'
    top = read(layout / 'index.json')
    need(len(top['manifests']) == 1 and top['manifests'][0]['digest'] == data['digests']['controller'], 'Wrong controller OCI root')
    scan_input = evidence / 'controller-input.tar'
    with tarfile.open(scan_input, 'w') as target:
        for path in [layout / 'oci-layout', layout / 'index.json', *sorted((layout / 'blobs/sha256').iterdir())]:
            need(path.is_file() and not path.is_symlink(), 'Linked/nonregular scan input')
            if path.parent.name == 'sha256':
                need(re.fullmatch('[a-f0-9]{64}', path.name) and sha(path) == path.name, 'Altered OCI scan blob')
            target.add(path, arcname=path.relative_to(layout).as_posix(), recursive=False)
    report = evidence / 'trivy-controller.json'
    run([str(trivy), 'image', '--input', str(layout), '--platform', 'linux/amd64', '--scanners', 'vuln',
         '--timeout', '10m', '--format', 'json', '--output', str(report)])
    result = read(report)
    need(result.get('SchemaVersion') == 2 and isinstance(result.get('Results'), list) and result['Results'], 'Missing scanner results')
    counts = {'critical': 0, 'highFixable': 0}
    for item in result['Results']:
        vulnerabilities = item.get('Vulnerabilities', [])
        need(isinstance(vulnerabilities, list), 'Invalid vulnerability results')
        for value in vulnerabilities:
            if value['Severity'] == 'CRITICAL':
                counts['critical'] += 1
            elif value['Severity'] == 'HIGH' and value.get('FixedVersion', ''):
                counts['highFixable'] += 1
    need(not any(counts.values()), 'Existing CRITICAL/fixable-HIGH release threshold failed')
    write(bundle / 'release-security.json', dict(common(bundle), status='PASS', scanner=dict(name='trivy', version='0.76.2',
          archiveSHA256=TRIVY_ARCHIVE, binarySHA256=sha(trivy)), images={'controller': dict(status='PASS',
          digest=data['digests']['controller'], reportSHA256=sha(report), inputArchiveSHA256=sha(scan_input), **counts)}))


def safe_failure_status(value):
    # Cleanup emits this shape; free-form messages and unknown values stay private.
    if not isinstance(value, dict) or set(value) != {'execution', 'conditions'}:
        return None
    if not isinstance(value['execution'], dict) or not isinstance(value['conditions'], list):
        return None
    results = {'Ready', 'Failed', 'ReconcileBlocked', 'Destroyed', 'Retained', 'RunSucceeded'}
    reasons = {'InvalidExecutionContract', 'Cancelled', 'ExecutionBlocked', 'NoChanges', 'Verified', 'ExecutionFailed'}
    execution = {key: item for key, item in value['execution'].items()
                 if (key == 'result' and isinstance(item, str) and item in results)
                 or (key == 'reason' and isinstance(item, str) and item in reasons)
                 or (key == 'sequence' and type(item) is int and 0 <= item <= 2147483647)}
    conditions = []
    for item in value['conditions'][:32]:
        if isinstance(item, dict) and item.get('type') == 'Ready' and item.get('status') in ('True', 'False', 'Unknown'):
            condition = dict(type='Ready', status=item['status'])
            if isinstance(item.get('reason'), str) and item['reason'] in reasons:
                condition['reason'] = item['reason']
            conditions.append(condition)
    return dict(execution=execution, conditions=conditions) if execution or conditions else None


def accept(tools):
    bundle, evidence = paths()
    manifest(bundle)
    need(not any(os.environ.get(key) for key in ('GH_TOKEN', 'GITHUB_TOKEN')), 'Do not expose publication tokens to tests')
    for engine, mode, _ in CASES:
        result = evidence / ('acceptance-' + engine + '-' + mode + '.json')
        env = dict(os.environ, ACCEPTANCE_INPUT_MODE='producer-in-job', LOCAL_BUNDLE=str(bundle),
                   LOCAL_BUNDLE_PROOF=str(evidence / 'producer-binding.json'), CANDIDATE_SHA=SOURCE,
                   ACCEPTED_MANIFEST_SHA256=sha(bundle / 'manifest.json'), ACCEPTANCE_RESULT_PATH=str(result),
                   VERSION=VERSION, ENGINE=engine, MODE=mode)
        log_path = evidence / ('private-' + engine + '-' + mode + '.log')
        try:
            with log_path.open('xb') as log:
                run(['bash', str(tools / '.github/ci/accept-packaged-candidate.sh')], env=env, stdout=log, stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError:
            with log_path.open(errors='replace') as log:
                for line in log:
                    message = line.rstrip('\r\n')
                    match = re.fullmatch(r'Acceptance assertion failed at script line ([1-9][0-9]{0,5}) \(exit ([0-9]{1,3})\)', message)
                    if match and 1 <= int(match[2]) <= 255:
                        print('Acceptance ' + engine + '/' + mode + ': ' + message, file=sys.stderr)
                    if len(message) <= 8192:
                        try:
                            status = safe_failure_status(json.loads(message))
                        except ValueError:
                            status = None
                        if status:
                            print('Acceptance ' + engine + '/' + mode + ' status: ' + json.dumps(status, sort_keys=True), file=sys.stderr)
            raise
        check_case(read(result), engine, mode, common(bundle))


def check_case(receipt, engine, mode, ctx):
    need(receipt.get('status') == 'PASS' and type(receipt.get('nativeExit')) is int and receipt.get('nativeExit') == 0
         and receipt.get('assertionsComplete') is True and receipt.get('cleanupComplete') is True,
         'Acceptance or owned cleanup incomplete')
    want = dict(engine=engine, mode=mode, candidateSHA=SOURCE, sourceTree=TREE,
                bundleManifestSHA256=ctx['bundleManifestSHA256'], controlPlaneSHA=ctx['workflowSHA'],
                currentWorkflowRunID=ctx['runID'], currentWorkflowRunAttempt=ctx['runAttempt'], job='verified_package')
    need(all(receipt.get(key) == value for key, value in want.items()), 'Acceptance belongs to different artifacts/run')


def evidence():
    bundle, folder = paths()
    ctx, checks, receipts = common(bundle), {}, {}
    for engine, mode, name in CASES:
        source = folder / ('acceptance-' + engine + '-' + mode + '.json')
        check_case(read(source), engine, mode, ctx)
        destination = bundle / source.name
        need(not destination.exists(), 'Acceptance receipt collision')
        shutil.copyfile(source, destination)
        receipts[name] = dict(file=destination.name, sha256=sha(destination))
        checks[name] = dict(status='PASS')
    checks['security'] = dict(status='PASS')
    qualification = bundle / 'source-correspondence.json'
    shutil.copyfile(folder / qualification.name, qualification)
    need(read(bundle / 'release-security.json')['status'] == 'PASS', 'No successful actual artifact scan')
    write(bundle / 'release-acceptance.json', dict(ctx, status='PASS', checks=checks, acceptanceReceipts=receipts,
          securityReceipt=dict(file='release-security.json', sha256=sha(bundle / 'release-security.json')),
          qualificationReceipt=dict(file=qualification.name, sha256=sha(qualification))))


def review_request():
    bundle, folder = paths()
    ctx, data = common(bundle), manifest(bundle)
    proof = read(bundle / 'source-publication-proof.json')
    need(proof.get('status') == 'PASS' and proof.get('anonymousRead') is True, 'No real anonymous source proof')
    policy = proof.get('sourceOnlyPolicySHA256', '')
    need(re.fullmatch('[a-f0-9]{64}', policy), 'Source proof does not bind its scoped publication policy')
    request = dict(schema=1, status='pending', version=VERSION,
        **{key: value for key, value in ctx.items() if key != 'schema'},
        sourceIndexSHA256=data['upstream_sources']['source_index_sha256'],
        sourceArchiveSHA256=data['source_archive_sha256'], sourceOCIDigest=data['source_oci_digest'],
        digests=data['digests'], acceptanceSHA256=sha(bundle / 'release-acceptance.json'),
        securitySHA256=sha(bundle / 'release-security.json'), sourceProofSHA256=sha(bundle / 'source-publication-proof.json'),
        upstreamVerificationSHA256=sha(bundle / 'upstream-source-verification.json'),
        qualificationSHA256=sha(bundle / 'source-correspondence.json'), sourceOnlyPolicySHA256=policy,
        unresolved=['Artifact-specific maintainer and peer review of this exact bundle remains pending'])
    write(folder / 'approval-request.json', request)
    write(folder / 'sanitized-checks.json', dict(common(bundle), status='AWAITING_ARTIFACT_REVIEW',
          checks=read(bundle / 'release-acceptance.json')['checks'], sourceAnonymousRead=True,
          acceptanceSHA256=request['acceptanceSHA256'], securitySHA256=request['securitySHA256'],
          qualificationSHA256=request['qualificationSHA256'], sourceProofSHA256=request['sourceProofSHA256']))
    with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a') as output:
        output.write('\n## Sanitized artifact review request\n\nThis is pending, not approval.\n\n```json\n'
                     + json.dumps(request, sort_keys=True, indent=2) + '\n```\n')


def gh_json(endpoint):
    return json.loads(subprocess.check_output(['gh', 'api', endpoint], text=True))


def wait_review(tools, seconds):
    bundle, _ = paths()
    ctx = context()
    need(0 <= seconds <= 5400, 'Bounded approval wait required')
    relative = 'licensing/artifact-reviews/' + VERSION + '-' + ctx['runID'] + '.json'
    summary = Path(os.environ['GITHUB_STEP_SUMMARY'])
    with summary.open('a') as stream:
        stream.write('\n## Artifact-specific review pending\n\nProduct: `' + SOURCE + '`; workflow: `' + ctx['workflowSHA']
                     + '`; run: `' + ctx['runID'] + '` attempt `' + ctx['runAttempt'] + '`.\n\nManifest SHA-256: `'
                     + sha(bundle / 'manifest.json') + '`.\n\nA normal reviewed PR on main must supply `' + relative
                     + '`. No binary artifact is uploaded while this gate waits.\n')
    deadline = time.monotonic() + seconds
    while True:
        result = subprocess.run(['gh', 'api', 'repos/' + REPO + '/contents/' + relative + '?ref=main'], capture_output=True, text=True)
        if result.returncode == 0:
            response = json.loads(result.stdout)
            need(response['encoding'] == 'base64' and response['size'] <= 65536, 'Invalid main attestation content')
            body = base64.b64decode(response['content'], validate=False)
            path = bundle / 'artifact-review.json'
            need(not path.exists(), 'Review receipt collision')
            path.write_bytes(body)
            run(['python3', str(tools / 'scripts/check-license.py'), '--release', '--artifact-review', str(path), '--bundle', str(bundle)])
            return
        need('HTTP 404' in result.stderr, 'Cannot verify main review state')
        need(time.monotonic() < deadline, 'Artifact review remains pending; public binary upload refused')
        time.sleep(min(30, max(0, deadline - time.monotonic())))


def verify_producer():
    ctx = context('promote_verified')
    result = gh_json('repos/' + REPO + '/actions/runs/' + ctx['runID'])
    need(str(result['id']) == ctx['runID'] and str(result['run_attempt']) == ctx['runAttempt']
         and result['event'] == 'workflow_dispatch' and result['head_branch'] == 'main'
         and result['head_sha'] == ctx['workflowSHA'] and result['head_repository']['full_name'] == REPO
         and result['path'].split('@')[0] == '.github/workflows/release-candidate.yml'
         and result['status'] == 'in_progress' and result['conclusion'] is None, 'Wrong current workflow run')
    mode = os.environ.get('IACSTACK_PROMOTION_MODE', 'same-run')
    need(mode in ('same-run', 'approved-producer'), 'Unknown promotion input mode')
    producer = dict(runID=ctx['runID'], runAttempt=ctx['runAttempt'], workflowSHA=ctx['workflowSHA'])
    if mode == 'approved-producer':
        event = read(os.environ['GITHUB_EVENT_PATH'])
        inputs = event.get('inputs', {})
        original, attempt = os.environ.get('PRODUCER_RUN_ID', ''), os.environ.get('PRODUCER_RUN_ATTEMPT', '')
        need(re.fullmatch('[1-9][0-9]*', original) and re.fullmatch('[1-9][0-9]*', attempt)
             and original != ctx['runID'] and inputs.get('operation') == 'promote-verified'
             and inputs.get('version') == VERSION and inputs.get('evidence_run_id') == original
             and inputs.get('producer_run_attempt') == attempt
             and inputs.get('accepted_manifest_sha256') == os.environ.get('ACCEPTED_MANIFEST_SHA256')
             and re.fullmatch('[a-f0-9]{64}', os.environ.get('ACCEPTED_MANIFEST_SHA256', '')),
             'Explicit original producer/attempt/manifest inputs are required')
        result = gh_json('repos/' + REPO + '/actions/runs/' + original)
        need(str(result['id']) == original and str(result['run_attempt']) == attempt
             and result['event'] == 'workflow_dispatch' and result['head_branch'] == 'main'
             and result['head_repository']['full_name'] == REPO and result['repository']['full_name'] == REPO
             and result['path'].split('@')[0] == '.github/workflows/release-candidate.yml'
             and result['status'] == 'completed' and result['conclusion'] in ('success', 'failure')
             and re.fullmatch('[a-f0-9]{40}', result['head_sha']), 'Original producer run is not a completed trusted main workflow')
        need(gh_json('repos/' + REPO + '/compare/' + result['head_sha'] + '...' + ctx['workflowSHA'])['status'] in ('ahead', 'identical'),
             'Original producer is outside the current trusted main lineage')
        producer = dict(runID=original, runAttempt=attempt, workflowSHA=result['head_sha'])
    pages = json.loads(subprocess.check_output(['gh', 'api', '--paginate', '--slurp',
        'repos/' + REPO + '/actions/runs/' + producer['runID'] + '/jobs?per_page=100&filter=latest'], text=True))
    all_jobs = [job for page in pages for job in page['jobs']]
    jobs = [job for job in all_jobs if job['name'] == 'Build, verify and publish approved source']
    need(len(jobs) == 1 and jobs[0]['status'] == 'completed' and jobs[0]['conclusion'] == 'success'
         and str(jobs[0]['run_attempt']) == producer['runAttempt'], 'Original/current producer job is not successful')
    if mode == 'approved-producer':
        if result['conclusion'] == 'failure':
            failed = [job for job in all_jobs if job.get('conclusion') not in ('success', 'skipped')]
            need(len(failed) == 1 and failed[0]['name'] == 'Promote verified OCI bundle to GHCR'
                 and failed[0]['status'] == 'completed' and failed[0]['conclusion'] == 'failure'
                 and str(failed[0]['run_attempt']) == producer['runAttempt'], 'Original workflow failed outside promotion')
        pages = json.loads(subprocess.check_output(['gh', 'api', '--paginate', '--slurp',
            'repos/' + REPO + '/actions/runs/' + producer['runID'] + '/artifacts?per_page=100'], text=True))
        artifacts = [item for page in pages for item in page['artifacts']
                     if item['name'] == 'release-candidate-bundle-' + producer['runAttempt']]
        need(len(artifacts) == 1 and artifacts[0]['expired'] is False
             and str(artifacts[0]['workflow_run']['id']) == producer['runID']
             and artifacts[0]['workflow_run']['head_sha'] == producer['workflowSHA'],
             'Exact approved producer artifact is absent, expired or ambiguous')
    return producer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['bind', 'scan', 'accept', 'evidence', 'review-request', 'wait-review', 'verify-producer'])
    parser.add_argument('--tools', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--trivy', type=Path)
    parser.add_argument('--trivy-archive', type=Path)
    parser.add_argument('--wait-seconds', type=int, default=3600)
    args = parser.parse_args()
    if args.phase == 'bind': bind()
    elif args.phase == 'scan': scan(args.trivy, args.trivy_archive)
    elif args.phase == 'accept': accept(args.tools)
    elif args.phase == 'evidence': evidence()
    elif args.phase == 'review-request': review_request()
    elif args.phase == 'wait-review': wait_review(args.tools, args.wait_seconds)
    else: print(json.dumps(verify_producer(), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit('One-run release gate refused: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__))

#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bind the in-job acceptance route to its real protected producer and bytes."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import os
import stat
import subprocess
import urllib.request

REPO = 'iacstack/iac-stack-controller'
WORKFLOW = '.github/workflows/release-candidate.yml'
WORKFLOW_REF = REPO + '/' + WORKFLOW + '@refs/heads/main'
PRODUCT = '441065d5efef9e6b9236f6c97954dec6258b4d0a'
TREE = '06bf0c333064b252bfa7a7a770dd098d4289749d'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def bounded(path, root):
    path = Path(path).absolute()
    require(path.is_relative_to(root) and path != root and
            not any(p.is_symlink() for p in [path, *path.parents]), 'Unsafe in-job evidence path')
    return path


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4 * 1024 ** 2,
            'Missing/unsafe evidence JSON')
    return json.loads(path.read_text())


def git(root, ref):
    return subprocess.check_output(['git', '-C', str(root), 'rev-parse', ref], text=True).strip()


def public_current_run(run_id):
    request = urllib.request.Request('https://api.github.com/repos/' + REPO + '/actions/runs/' + run_id,
        headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'iacstack-in-job-acceptance'})
    # Anonymous GET only. API denial/unknown state is a failure, never a token fallback.
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def validate(env=os.environ, get_run=public_current_run):
    require(env.get('ACCEPTANCE_INPUT_MODE') == 'producer-in-job', 'Explicit producer-in-job mode required')
    require(not env.get('GH_TOKEN') and not env.get('GITHUB_TOKEN'), 'No token is permitted in acceptance/Docker environment')
    require(env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_REPOSITORY') == REPO and
            env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_REF') == 'refs/heads/main' and
            env.get('GITHUB_WORKFLOW_REF') == WORKFLOW_REF and env.get('GITHUB_JOB') == 'verified_package',
            'Only the protected main qualify producer job can use this mode')
    require(env.get('ENGINE') in ('terraform', 'tofu') and env.get('MODE') in ('install', 'upgrade'), 'Invalid acceptance case')
    run_id, attempt = env['GITHUB_RUN_ID'], env['GITHUB_RUN_ATTEMPT']
    require(run_id.isdigit() and attempt.isdigit(), 'Invalid current workflow identity')
    control = env['GITHUB_WORKFLOW_SHA']
    require(len(control) == 40 and all(c in '0123456789abcdef' for c in control) and env['GITHUB_SHA'] == control,
            'Workflow/control-plane SHA differs')
    workspace = Path(env['GITHUB_WORKSPACE']).resolve()
    require(git(Path(__file__).resolve().parents[2], 'HEAD') == control, 'Checked-out tools differ from the trusted workflow')
    event = read(Path(env['GITHUB_EVENT_PATH']))
    require(event.get('inputs', {}).get('operation') == 'qualify', 'Official qualify operation required')
    actual = get_run(run_id)
    require(actual['id'] == int(run_id) and actual['run_attempt'] == int(attempt) and
            actual['repository']['full_name'] == REPO and actual['head_repository']['full_name'] == REPO and
            actual['head_sha'] == control and actual['head_branch'] == 'main' and actual['event'] == 'workflow_dispatch' and
            actual['path'].split('@')[0] == WORKFLOW and actual['status'] == 'in_progress' and actual['conclusion'] is None,
            'Actual current producer run is not the expected active main workflow')
    root = Path(env.get('CANDIDATE_DIR', str(workspace / 'candidate'))).resolve()
    require(env['CANDIDATE_SHA'] == PRODUCT and env['VERSION'] == 'v0.5.0' and
            git(root, 'HEAD') == PRODUCT and git(root, 'HEAD^{tree}') == TREE, 'Wrong immutable product checkout')
    temporary = Path(env['RUNNER_TEMP']).resolve()
    bundle = bounded(env['LOCAL_BUNDLE'], temporary)
    proof_path = bounded(env['LOCAL_BUNDLE_PROOF'], temporary)
    require(not proof_path.is_relative_to(bundle), 'Producer proof must be outside the immutable bundle')
    proof = read(proof_path)
    expected = dict(product_sha=PRODUCT, product_tree=TREE, version='v0.5.0', repository=REPO,
                    control_plane_sha=control, workflow_ref=WORKFLOW_REF, run_id=run_id,
                    run_attempt=attempt, job='verified_package')
    require(proof.get('schema') == 1 and all(proof.get(k) == v for k, v in expected.items()), 'Producer binding differs')
    manifest_sha = sha(bundle / 'manifest.json')
    require(manifest_sha == env['ACCEPTED_MANIFEST_SHA256'] == proof['manifest_sha256'], 'Accepted builder manifest differs')
    manifest = read(bundle / 'manifest.json')
    require(manifest['source_sha'] == PRODUCT and manifest['source_tree'] == TREE and manifest['version'] == 'v0.5.0',
            'Bundle source/tree/version differs')
    relative = PurePosixPath(proof['files_manifest'])
    require(not relative.is_absolute() and '..' not in relative.parts, 'Unsafe producer file-manifest locator')
    files_path = bounded(proof_path.parent / str(relative), temporary)
    require(not files_path.is_relative_to(bundle) and sha(files_path) == proof['files_manifest_sha256'], 'Producer file-manifest differs')
    files = read(files_path)
    require(files.get('schema') == 1 and files.get('files'), 'Empty producer file manifest')
    listed = set()
    for row in files['files']:
        relative = PurePosixPath(row['path'])
        require(not relative.is_absolute() and '..' not in relative.parts and str(relative) not in listed,
                'Unsafe/duplicate producer payload locator')
        file = bounded(bundle / str(relative), bundle)
        require(file.is_file() and stat.S_ISREG(file.stat().st_mode) and file.stat().st_size == row['size'] and
                file.stat().st_mode & 0o222 == 0 and sha(file) == row['sha256'], 'Producer payload bytes/mode differ')
        listed.add(str(relative))
    actual_files = set()
    for file in bundle.rglob('*'):
        require(not file.is_symlink(), 'Linked bundle payload')
        if file.is_file():
            actual_files.add(file.relative_to(bundle).as_posix())
        else:
            require(file.is_dir(), 'Special bundle payload')
    require(actual_files == listed, 'Producer payload set differs')
    result_path = bounded(env['ACCEPTANCE_RESULT_PATH'], temporary)
    require(not result_path.is_relative_to(bundle) and not result_path.exists(), 'Fresh external result path required')
    return dict(schema=1, candidateSHA=PRODUCT, sourceTree=TREE, bundleManifestSHA256=manifest_sha,
                controlPlaneSHA=control, currentWorkflowRunID=run_id, currentWorkflowRunAttempt=attempt,
                currentWorkflowJob='verified_package', job='verified_package', engine=env['ENGINE'], mode=env['MODE'])


def receipt(binding, exit_code, assertions, cleanup, env=os.environ):
    require(sha(Path(env['LOCAL_BUNDLE']) / 'manifest.json') == binding['bundleManifestSHA256'], 'Bundle manifest changed during acceptance')
    passed = exit_code == 0 and assertions and cleanup
    result = dict(binding, status='PASS' if passed else 'FAIL', nativeExit=exit_code,
                  assertionsComplete=assertions, cleanupComplete=cleanup)
    path = bounded(env['ACCEPTANCE_RESULT_PATH'], Path(env['RUNNER_TEMP']).resolve())
    with path.open('x') as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['validate', 'receipt'])
    parser.add_argument('--binding', type=Path)
    parser.add_argument('--exit-code', type=int)
    parser.add_argument('--assertions-complete', choices=['true', 'false'])
    parser.add_argument('--cleanup-complete', choices=['true', 'false'])
    args = parser.parse_args()
    try:
        if args.operation == 'validate':
            print(json.dumps(validate(), sort_keys=True))
        else:
            receipt(read(args.binding), args.exit_code, args.assertions_complete == 'true', args.cleanup_complete == 'true')
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, 'In-job acceptance refused: ' + str(error) + '\n')


if __name__ == '__main__':
    main()

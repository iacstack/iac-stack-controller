#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""One reviewed v0.5.0 Kind source correspondence; never release approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import urllib.request

REPO = 'iacstack/iac-stack-controller'
BASE = '5621d636c124acf473c1e263625ad9ef666428da'
PRODUCT = '441065d5efef9e6b9236f6c97954dec6258b4d0a'
TREE = '06bf0c333064b252bfa7a7a770dd098d4289749d'
KIND_RUN = 51326138605
CORE_RUN = 51365117683
HASHES = {
    'Dockerfile': ('5f84c47d8d15b07e40da499ec8945bcbccb70180e00fb80c971db1c3e1169d91', '5a04f5505daa8f6e591367d25cecc31ec0184e12d5fafd50de65f2c29c4beda7'),
    'scripts/collect-licenses.sh': ('f1ee60e3ec91116c7da66a3280173d810cbf8e49163f067f787e4ff89627e20a', 'ae5df80035e668afeb2231d4338025c6e1c3558f8a753d8e0040ccce13b3a476'),
    'charts/iacstack-controller/Chart.yaml': ('44572599cc6c867062a9f14022099d7e86ecd2a78ab9fc355ef86a896c8e15bd', '9fcd143e22ee214a8d1be5d211bf0e9aac6bd5153aa486edadb6eac220f7a987'),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def api(path):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'iacstack-v050-correspondence'}
    # Read-only gating step only; acceptance/build environments never receive this token.
    if os.environ.get('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    request = urllib.request.Request('https://api.github.com/repos/' + REPO + path, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def verified_jobs(run, jobs, run_id, sha, event, workflow, names):
    require(run['id'] == run_id and run['head_sha'] == sha and run['head_branch'] == 'main' and
            run['event'] == event and run['path'].split('@')[0] == workflow and
            run['repository']['full_name'] == REPO and run['head_repository']['full_name'] == REPO and
            run['status'] == 'completed' and run['conclusion'] == 'success', 'Actual run identity/status differs')
    selected = []
    for name in sorted(names):
        found = [j for j in jobs if j['name'] == name]
        require(len(found) == 1 and found[0]['run_id'] == run_id and
                found[0]['head_sha'] == sha and found[0]['status'] == 'completed' and
                found[0]['conclusion'] == 'success', 'Required real job missing, repeated or unsuccessful: ' + name)
        selected.append({k: found[0][k] for k in ('id', 'name', 'conclusion')})
    return selected


def source_proof(repository):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repository), *args])
    require(git('rev-parse', PRODUCT + '^{tree}').decode().strip() == TREE, 'Wrong fixed candidate tree')
    def blob(ref, path):
        return git('show', ref + ':' + path)
    paths = {r: git('ls-tree', '-r', '--name-only', r).decode().splitlines() for r in (BASE, PRODUCT)}
    def runtime(path):
        return (path in ('go.mod', 'go.sum', '.dockerignore') or
                path.startswith('config/') or
                path.startswith('charts/iacstack-controller/templates/') or
                path.startswith('charts/iacstack-controller/crds/') or
                path == 'charts/iacstack-controller/values.yaml' or
                (path.startswith(('api/', 'cmd/', 'internal/')) and path.endswith('.go') and not path.endswith('_test.go')))
    selected = {r: sorted(p for p in paths[r] if runtime(p)) for r in paths}
    require(selected[BASE] == selected[PRODUCT], 'Production input file set changed')
    manifest = []
    for path in selected[PRODUCT]:
        old, new = blob(BASE, path), blob(PRODUCT, path)
        require(old == new, 'Production input changed: ' + path)
        manifest.append({'path': path, 'sha256': digest(new)})
    changed_go = [p for p in git('diff', '--name-only', BASE, PRODUCT).decode().splitlines() if p.endswith('.go')]
    require(changed_go == ['internal/controller/run_request_continuous_test.go'], 'Unreviewed Go delta')
    for path, hashes in HASHES.items():
        require(tuple(digest(blob(r, path)) for r in (BASE, PRODUCT)) == hashes, 'Unreviewed build/metadata delta: ' + path)
    old, new = blob(BASE, 'Dockerfile'), blob(PRODUCT, 'Dockerfile')
    label_old = b'LABEL io.iacstack.project-license="AGPL-3.0-only"'
    require(old.count(label_old) == 2 and old.replace(label_old, b'LABEL io.iacstack.project-license="Apache-2.0"') == new,
            'Docker commands, tool versions or flags changed')
    require(blob(BASE, 'scripts/collect-licenses.sh').replace(b'# SPDX-License-Identifier: AGPL-3.0-only',
            b'# SPDX-License-Identifier: Apache-2.0') == blob(PRODUCT, 'scripts/collect-licenses.sh'), 'Collector runtime changed')
    return {
        'program_inputs': {'files': manifest, 'sha256': digest(canonical(manifest))},
        'dockerfile': {'old_sha256': HASHES['Dockerfile'][0], 'new_sha256': HASHES['Dockerfile'][1], 'labels_only': True},
        'allowed_metadata': {
            'chart': {'old_sha256': HASHES['charts/iacstack-controller/Chart.yaml'][0],
                      'new_sha256': HASHES['charts/iacstack-controller/Chart.yaml'][1],
                      'old_version': '0.1.1', 'new_version': '0.5.0', 'old_appVersion': 'v0.1.1', 'new_appVersion': 'v0.5.0',
                      'project_license_annotation': 'AGPL-3.0-only -> Apache-2.0'},
            'collector_spdx_only': dict(zip(('old_sha256', 'new_sha256'), HASHES['scripts/collect-licenses.sh'])),
            'test_only_go': changed_go,
            'legal_payloads': 'Project terms/notices changed; no assertion of identical image bytes or complete legal compliance.'}}


def collect(repository, get=api):
    proof = source_proof(repository)
    kind_names = {'Kind / ' + engine + ' / ' + group for engine in ('terraform', 'tofu')
                  for group in ('governance', 'independent', 'lifecycle', 'recovery', 'active-execution', 'adoption')}
    core_names = {'scope', 'controller', 'contract', 'workflow', 'helm', 'documentation / build', 'CI gate'}
    def actual(run_id, sha, event, workflow, names):
        run = get('/actions/runs/' + str(run_id))
        jobs, page = [], 1
        while True:
            batch = get('/actions/runs/' + str(run_id) + '/jobs?filter=latest&per_page=100&page=' + str(page))
            jobs.extend(batch['jobs'])
            if len(jobs) >= batch['total_count']:
                break
            require(batch['jobs'] and page < 10, 'Incomplete job pagination')
            page += 1
        return verified_jobs(run, jobs, run_id, sha, event, workflow, names)
    kind = actual(KIND_RUN, BASE, 'schedule', '.github/workflows/iacstack-kind-e2e.yml', kind_names)
    core = actual(CORE_RUN, PRODUCT, 'push', '.github/workflows/validate.yml', core_names)
    return dict(schema=1, profile='v050-fixed-kind-correspondence',
        baseline=dict(run_id=KIND_RUN, source_sha=BASE, event='schedule', branch='main',
                      workflow_path='.github/workflows/iacstack-kind-e2e.yml', conclusion='success', kind_jobs=kind),
        candidate=dict(source_sha=PRODUCT, source_tree=TREE, core_run_id=CORE_RUN, core_conclusion='success', core_jobs=core),
        limitations=dict(fresh_same_bundle_four_cases_required=True, not_release_approval=True,
                         historical_run_did_not_execute_candidate=True, security_and_distribution_gates_unchanged=True), **proof)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = collect(args.repository)
        with args.output.open('x') as stream:
            json.dump(result, stream, sort_keys=True, indent=2)
            stream.write('\n')
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, 'Source correspondence refused: ' + str(error) + '\n')


if __name__ == '__main__':
    main()

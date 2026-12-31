# SPDX-License-Identifier: Apache-2.0
"""Exercise loaded release images, packaged CLI and chart in disposable Kind clusters."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

import yaml

ROOT = Path(__file__).resolve().parents[2]
# Frozen migration inputs. Public examples now fetch a Git source instead of the ConfigMap.
EXAMPLES = Path(__file__).resolve().parent / 'fixtures/argo-migration'
WEB = EXAMPLES / 'terraform-nginx'
HELLO = EXAMPLES / 'kind-lab'
TYPED = ROOT / 'examples/typed-inputs'
NS, ARGO, DEMO = 'platform-system', 'argo-workflows', 'iacstack-quickstart'
OLD, NEW = 'v0.8.0', 'v0.8.5'
RELEASE = 'iacstack-controller'


def require(test, message):
    if not test:
        raise RuntimeError(message)


def run(*args, data=None):
    result = subprocess.run(args, input=data, text=True, capture_output=True, timeout=420)
    if result.returncode:
        # Never print stdin, workload descriptions, plans or full command arguments.
        raise RuntimeError(f'{args[0]} {args[1]} failed with exit {result.returncode}')
    return result.stdout.strip()


def k(*args, data=None):
    return run('kubectl', *args, data=data)


def get(ns, kind, name):
    return json.loads(k('-n', ns, 'get', kind, name, '-o', 'json'))


def uid(ns, kind, name):
    return get(ns, kind, name)['metadata']['uid']


def wait_stack(name, pending=False, after=0, ns=NS):
    deadline = time.monotonic() + 480
    while time.monotonic() < deadline:
        status = get(ns, 'iacstack', name).get('status', {})
        x = status.get('execution', {})
        if x.get('sequence', 0) > after:
            if pending and x.get('approval', {}).get('pending'):
                return x
            if x.get('finishedAt') or x.get('closure') in ('Confirmed', 'Unknown'):
                expected = 'NoChanges' if ns != NS else 'Verified'
                require(not pending and (x.get('result'), x.get('reason'), x.get('closure')) ==
                        ('Ready', expected, 'Confirmed'), f'{name} did not reach confirmed {expected}')
                return x
        time.sleep(3)
    raise TimeoutError(f'{name} pending={pending} after={after}')


def review(plan, name, drift):
    if name == 'hello-stack':
        required = ('hello-stack', 'iacstack-quickstart', 'Hello from Kind',
                    '1 to add, 0 to change, 0 to destroy')
        require(re.search(r'automount_service_account_token\s*=\s*false', plan), 'Unexpected token mount')
    elif drift:
        required = ('iacstack-demo', '0 to add, 1 to change, 0 to destroy')
        require(re.search(r'\breplicas\s*=\s*(?:"5"|5)\s*->\s*(?:"2"|2)(?:\s|$)', plan), 'Unexpected drift')
    else:
        required = ('nginx:1.28-alpine', 'iacstack-demo', '3 to add, 0 to change, 0 to destroy')
        require(re.search(r'\breplicas\s*=\s*(?:"2"|2)(?:\s|$)', plan), 'Unexpected replica count')
    require(all(value in plan for value in required), 'Unexpected plan contents')


def approve(cluster, cli, name, after=0):
    x = wait_stack(name, pending=True, after=after)
    plan_id = x['approval']['planID']
    workflow = x['workflowUID']
    require(workflow and plan_id and x['approval']['workflowUID'] == workflow, 'Missing plan identity')
    review(run(cli, 'plan', name, '-n', NS), name, after > 0)
    current = get(NS, 'iacstack', name)['status']['execution']
    require(k('config', 'current-context') == 'kind-' + cluster and current['approval']['pending']
            and current['workflowUID'] == current['approval']['workflowUID'] == workflow
            and current['approval']['planID'] == plan_id, 'Plan changed during review')
    run(cli, 'approve', name, '-n', NS, '--plan-id', plan_id)
    done = wait_stack(name, after=after)
    require(done['workflowUID'] == workflow == uid(ARGO, 'workflow', done['workflow']), 'Workflow changed')
    run(cli, 'steps', name, '-n', NS)
    run(cli, 'status', name, '-n', NS)
    print('PASS', name, 'drift' if after else 'creation', done['sequence'], flush=True)
    return done


def crds():
    return {c['metadata']['name']: c['metadata']['uid'] for c in
            json.loads(k('get', 'crd', '-o', 'json'))['items'] if c['spec']['group'] == 'iacstack.io'}


def packaged_crds(chart):
    # Some Helm versions concatenate files without YAML document separators.
    with tarfile.open(chart) as archive:
        crds = [yaml.safe_load(archive.extractfile(member)) for member in archive
                if member.isfile() and member.name.startswith('iacstack-controller/crds/')
                and member.name.endswith('.yaml')]
    require(len(crds) == 7 and all(obj['kind'] == 'CustomResourceDefinition' for obj in crds),
            'Expected seven packaged CRDs')
    return crds


def schemas(chart, upgrade):
    objects = packaged_crds(chart)
    raw = yaml.safe_dump_all(objects)
    expected = {obj['metadata']['name']: obj['spec'] for obj in objects}
    require(len(expected) == 7 and expected.keys() == crds().keys(), 'Wrong CRD set')
    if upgrade:
        for opts in (['--dry-run=server'], []):
            k('apply', '--field-manager=helm', *opts, '-f', '-', data=raw)
    schema = json.loads(k('get', 'crd', 'iacstacks.iacstack.io', '-o', 'json'))
    props = schema['spec']['versions'][0]['schema']['openAPIV3Schema']['properties']
    require({'outputs', 'executionData', 'inputRefs'} <= props['spec']['properties'].keys()
            and {'executionDataPublication', 'outputPublication'} <= props['status']['properties'].keys(),
            'Missing 0.8.5 schema')


def install(chart, image, values):
    repo, version = image.rsplit(':', 1)
    run('helm', 'upgrade', '--install', RELEASE, chart, '-n', NS, '--create-namespace',
        '-f', values, '--set', f'image.repository={repo},image.pullPolicy=Never',
        '--set-string', 'image.tag=' + version, '--wait', '--timeout', '5m')
    ready(image)


def ready(image):
    k('-n', NS, 'rollout', 'status', 'deployment/' + RELEASE, '--timeout=180s')
    spec = get(NS, 'deployment', RELEASE)['spec']
    require(spec['template']['spec']['containers'][0]['image'] == image, 'Unexpected controller image')
    pods = json.loads(k('-n', NS, 'get', 'pods', '-o', 'json'))['items']
    live = [p for p in pods if not p['metadata'].get('deletionTimestamp')]
    require(len(live) == spec['replicas'] and all(p['spec']['containers'][0]['image'] == image
            and p['status']['containerStatuses'][0]['ready'] for p in live), 'Unexpected running controller')


def argo_examples(cluster, cli, images, legacy, version_tag=NEW, runtime=False):
    k('apply', '-f', WEB / 'resources.yaml')
    k('create', 'configmap', 'nginx-module', '-n', ARGO, '--from-file=' + str(WEB / 'main.tf'),
      '--from-file=' + str(WEB / 'index.html'))
    k('patch', 'configmap', 'nginx-module', '-n', ARGO, '--type=merge', '-p', '{"immutable":true}')
    # Runtime tests use frozen migration inputs and load only the selected local images.
    fixture_tag = 'v0.8.6' if runtime else version_tag
    manifests = EXAMPLES / fixture_tag
    run(cli, 'contract', 'validate', manifests / 'workflow.yaml')
    for manifest, tool in [(manifests / 'workflow.yaml', 'terraform'), (manifests / 'quickstart-manual.yaml', 'opentofu')]:
        for obj in yaml.safe_load_all(manifest.read_text()):
            # Co-locate the two examples without replacing either Role or its binding.
            if obj['kind'] in ('Role', 'RoleBinding'):
                obj['metadata']['name'] += '-hello'
                if obj['kind'] == 'RoleBinding':
                    obj['roleRef']['name'] += '-hello'
            elif obj['kind'] == 'WorkflowTemplate':
                containers = [t['container'] for t in obj['spec']['templates'] if 'container' in t]
                require(len(containers) == 4, 'Missing runner step')
                for c in containers:
                    require(c['image'] == f'ghcr.io/iacstack/iacstack-runner-{tool}:{fixture_tag}', 'Wrong version')
                    c.update(image=images['runner-' + tool], imagePullPolicy='Never')
                    if runtime:
                        require(c['command'] == ['bash', '-c'], 'Unexpected native script')
                        wrapper = (ROOT / 'tests/e2e/prepare-step.sh').read_text()
                        c['command'] = ['bash', '-ec', wrapper, '--', '-c']
            else:
                continue
            k('create', '-f', '-', data=json.dumps(obj))
    web = yaml.safe_load((WEB / 'stack.yaml').read_text())
    if legacy:
        del web['spec']['reconciliation']  # No scheduled activity during migration.
    k('create', '-f', '-', data=json.dumps(web))
    first = approve(cluster, cli, 'web-stack')
    replicas(2)
    if not legacy:
        k('-n', DEMO, 'scale', 'deployment/iacstack-demo', '--replicas=5')
        replicas(5)
        second = approve(cluster, cli, 'web-stack', first['sequence'])
        require(first['workflowUID'] != second['workflowUID'], 'Expected a new workflow')
        replicas(2)
    k('create', '-f', HELLO / 'quickstart-stack.yaml')
    approve(cluster, cli, 'hello-stack')
    account = get(DEMO, 'sa', 'hello-stack')
    require(account['metadata']['annotations']['message'] == 'Hello from Kind'
            and account['automountServiceAccountToken'] is False, 'Wrong ServiceAccount')


def replicas(expected):
    k('-n', DEMO, 'rollout', 'status', 'deployment/iacstack-demo', '--timeout=180s')
    deployment = get(DEMO, 'deployment', 'iacstack-demo')
    require(deployment['spec']['replicas'] == deployment['status']['availableReplicas'] == expected,
            'Wrong NGINX replica count')
    page = k('get', '--raw', '/api/v1/namespaces/iacstack-quickstart/services/iacstack-demo:80/proxy/')
    require(page == (WEB / 'index.html').read_text().strip(), 'NGINX did not serve the sample page')


def snapshot():
    names = ['hello-stack', 'web-stack']
    stacks = [get(NS, 'iacstack', n) for n in names]
    records = []
    for s in stacks:
        x = s['status']['execution']
        require((x['result'], x['reason'], x['closure']) == ('Ready', 'Verified', 'Confirmed')
                and x['workflowUID'] == uid(ARGO, 'workflow', x['workflow']), 'Legacy execution changed')
        records.append((s['metadata']['uid'], x['sequence'], x['intentHash'], x['workflowUID']))
    state = k('-n', ARGO, 'exec', 'inspect-state', '--', 'bash', '-euc',
              'for f in /state/platform-system/*/*/terraform.tfstate; do '
              'jq -er \'[.lineage,.serial]|@tsv\' "$f"; sha256sum "$f"; done')
    require(len(state.splitlines()) == 4 and all(uid in state for uid, *_ in records), 'Missing state')
    return (crds(), records, state, uid(ARGO, 'pvc', 'iacstack-kind-state'),
            uid(DEMO, 'deployment', 'iacstack-demo'), uid(DEMO, 'sa', 'hello-stack'),
            uid(DEMO, 'svc', 'iacstack-demo'))


def migrate(chart, current, previous, *, capture=snapshot):
    pod = dict(apiVersion='v1', kind='Pod', metadata=dict(name='inspect-state', namespace=ARGO),
               spec=dict(automountServiceAccountToken=False, volumes=[dict(name='state',
                         persistentVolumeClaim=dict(claimName='iacstack-kind-state', readOnly=True))],
                         containers=[dict(name='check', image=previous['runner-terraform'], imagePullPolicy='Never',
                                          command=['sleep', '1800'], volumeMounts=[
                                              dict(name='state', mountPath='/state', readOnly=True)])]))
    k('create', '-f', '-', data=json.dumps(pod))
    k('-n', ARGO, 'wait', '--for=condition=Ready', 'pod/inspect-state', '--timeout=120s')
    before = capture()
    schemas(chart, True)
    install(chart, current['controller'], WEB / 'values.yaml')
    require(capture() == before, 'Upgrade changed legacy identities or state')
    run('helm', 'rollback', RELEASE, '1', '-n', NS, '--wait', '--timeout', '5m')
    ready(previous['controller'])
    schemas(chart, False)
    require(capture() == before, 'Rollback changed legacy identities or state')
    install(chart, current['controller'], WEB / 'values.yaml')
    require(capture() == before, 'Restoration changed legacy identities or state')
    print('PASS upgrade, rollback and restoration with Terraform and OpenTofu', flush=True)


def exercise(base, profile, prefix='iacstack', version_tag=NEW, runtime=False):
    cluster = 'release-085-' + uuid.uuid4().hex[:10]
    legacy = profile == 'upgrade'
    cli = base / 'kubectl-iacstack'
    chart = base / f'iacstack-controller-{version_tag[1:]}.tgz'
    if version_tag == 'v0.8.7':
        baseline = 'v0.8.5'
        baseline_hash = '3fea921dc5ae4d7eab8423a89e1e75b61c7bb608c0562e295aee580221e89864'
    else:
        baseline = OLD
        baseline_hash = '71f1a25a9a8be578ade4962ef890afdb05205e3f55b609bd07f7681ab2065aa6'
    previous = base / f'iacstack-controller-{baseline[1:]}.tgz'
    require(run(cli, 'version') == 'kubectl-iacstack ' + version_tag, 'Incorrect packaged CLI')
    require(hashlib.sha256((base / 'argo.tgz').read_bytes()).hexdigest() ==
            'df3d4983a9718ab439da50073069fc952ab355a753e74888b6c5137b2e22ebf5', 'Argo chart changed')
    if legacy:
        require(hashlib.sha256(previous.read_bytes()).hexdigest() == baseline_hash, 'Baseline chart changed')
    require(cluster not in run('kind', 'get', 'clusters').split(), 'Cluster name collision')
    with tempfile.TemporaryDirectory() as work:
        os.environ['KUBECONFIG'] = str(Path(work) / 'kubeconfig')
        print('Starting Kind', profile, cluster, flush=True)
        try:
            run('kind', 'create', 'cluster', '--name', cluster, '--image', 'kindest/node:v1.35.0',
                '--kubeconfig', os.environ['KUBECONFIG'], '--wait', '3m')
            require(k('config', 'current-context') == 'kind-' + cluster, 'Incorrect context')
            loaded = {}
            for version in ([baseline, version_tag] if legacy else [version_tag]):
                images = {t: f'{prefix}-{t}:{version}' for t in ('controller', 'runner-terraform', 'runner-opentofu')}
                run('kind', 'load', 'docker-image', '--name', cluster, *images.values())
                loaded[version] = images
            if profile == 'tekton':
                tekton(base, chart, loaded[version_tag], runtime=runtime)
            else:
                run('helm', 'install', 'argo-workflows', base / 'argo.tgz', '-n', ARGO, '--create-namespace',
                    '--set', 'controller.extraEnv[0].name=DEFAULT_REQUEUE_TIME',
                    '--set-string', 'controller.extraEnv[0].value=1s', '--wait', '--timeout', '5m')
                images = loaded[baseline if legacy else version_tag]
                install(previous if legacy else chart, images['controller'], WEB / 'values.yaml')
                require(len(crds()) == 7, 'Incorrect CRD count')
                if not legacy:
                    schemas(chart, False)
                argo_examples(cluster, cli, images, legacy, baseline if legacy and runtime else version_tag,
                              runtime=runtime and not legacy)
                if legacy:
                    migrate(chart, loaded[version_tag], loaded[baseline])
        finally:
            run('kind', 'delete', 'cluster', '--name', cluster, '--kubeconfig', os.environ['KUBECONFIG'])
            require(cluster not in run('kind', 'get', 'clusters').split()
                    and not run('docker', 'ps', '-aq', '--filter', 'label=io.x-k8s.kind.cluster=' + cluster),
                    'Kind cleanup failed')
            print('PASS cleanup', profile, flush=True)


def tekton(base, chart, images, runtime=False):
    # Use Bash in the distributed runner. The extended generator image includes
    # Python and kubectl, which are not part of the base release.
    manifest = base / 'tekton.yaml'
    require(hashlib.sha256(manifest.read_bytes()).hexdigest() ==
            '029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f', 'Tekton manifest changed')
    k('apply', '--server-side', '-f', manifest)
    for deployment in ('controller', 'webhook'):
        k('-n', 'tekton-pipelines', 'rollout', 'status', 'deployment/tekton-pipelines-' + deployment,
          '--timeout=240s')
    ns = 'typed-tekton'
    k('create', 'namespace', ns)
    k('create', 'serviceaccount', 'typed-inputs', '-n', ns)
    values = yaml.safe_load((TYPED / 'values.yaml').read_text())
    values['nativeWorkflows'] = [profile for profile in values['nativeWorkflows']
                                 if profile.get('engine') == 'tekton']
    with tempfile.NamedTemporaryFile(mode='w') as f:
        yaml.safe_dump(values, f)
        f.flush()
        install(chart, images['controller'], f.name)
    schemas(chart, False)
    for tool, binary in (('terraform', 'terraform'), ('opentofu', 'tofu')):
        name = 'typed-' + tool
        pipeline = yaml.safe_load((TYPED / 'tekton.yaml').read_text())
        pipeline['metadata']['name'] = name
        step = pipeline['spec']['tasks'][0]['taskSpec']['steps'][0]
        step['image'] = images['runner-' + tool]
        step['command'] = ['bash', '-euc']
        module = (TYPED / 'main.tf').read_text()
        step['args'] = ["""set -o pipefail
umask 077
cd /tmp
export HOME=/tmp CHECKPOINT_DISABLE=1
cat >main.tf <<'MODULE'
""" + module + """MODULE
request=$(iacstack intent read)
ref=$(sha256sum main.tf | cut -d ' ' -f1)
test "$ref" = "$(jq -r .intent.sourceRef.version <<<"$request")"
iacstack intent get inputs > variables.tfvars.json
""" + binary + """ init -backend=false -input=false -no-color
""" + binary + """ plan -no-color -input=false -refresh=false -detailed-exitcode -var-file=variables.tfvars.json -out=plan
""" + binary + """ show -json plan | jq -e --slurpfile v variables.tfvars.json '
    (.variables | map_values(.value)) == $v[0] and .checks[0].status == "pass"
    and ((.resource_changes // []) | length == 0)' >/dev/null
jq -cj --arg uid "$IACSTACK_WORKFLOW_UID" --arg reference "$ref" '
    {uid:$uid, workflow, intentHash, reference:$reference, binding:("local:typed-inputs:" + .intent.uid),
     decision:"NoChanges"}' <<<"$request" >/tekton/results/signal
printf NoChanges >/tekton/results/decision
printf none >/tekton/results/plan-id
"""]
        if runtime:
            wrapper = (ROOT / 'tests/e2e/prepare-step.sh').read_text()
            step['command'] = ['bash', '-ec', wrapper, '--', '-euc']
        k('create', '-f', '-', data=json.dumps(pipeline))
        stack = yaml.safe_load((TYPED / 'stack.yaml').read_text())
        stack['metadata'].update(namespace=ns, name=name)
        stack['spec']['workflowRef']['name'] = name
        k('create', '-f', '-', data=json.dumps(stack))
        x = wait_stack(name, ns=ns)
        require(x['workflowUID'] == uid(ns, 'pipelinerun', x['workflow']), 'PipelineRun changed')
        print('PASS Tekton plan', tool, flush=True)


if __name__ == '__main__':
    for case in ('argo', 'upgrade', 'tekton'):
        exercise(Path(sys.argv[1]), case)

"""Offline guards for the dedicated packaged-candidate branch; never uses Docker."""
import hashlib
import gzip
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tarfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / '.github/ci/accept-packaged-candidate.sh').read_text()


def function(name):
    start = SCRIPT.index(name + '() {')
    end = SCRIPT.index('\n}', start) + 2
    return SCRIPT[start:end]


def bash(body, env=None):
    return subprocess.run(['bash', '-c', 'set -euo pipefail\n' + body],
                          env={**os.environ, **(env or {})}, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def controller_fixture():
    containers = [{'name': 'controller', 'image': 'candidate'}]
    volumes = [{'name': 'controller-config', 'configMap': {'name': 'mounted-config'}}]
    template = {'spec': {'containers': containers, 'volumes': volumes}}
    deployment = {'metadata': {'uid': 'deployment-owned', 'generation': 3,
                  'annotations': {'deployment.kubernetes.io/revision': '2'}},
                  'spec': {'replicas': 2, 'template': template},
                  'status': {'readyReplicas': 2, 'updatedReplicas': 2, 'observedGeneration': 3}}
    rs = {'metadata': {'uid': 'rs-current', 'annotations': {'deployment.kubernetes.io/revision': '2'},
                      'ownerReferences': [{'kind': 'Deployment', 'controller': True, 'uid': 'deployment-owned'}]},
          'spec': {'replicas': 2, 'template': template, 'selector': {'matchLabels': {'pod-template-hash': 'current'}}},
          'status': {'readyReplicas': 2}}
    config_digest = 'sha256:' + 'd' * 64
    repo_digest = 'example/candidate@sha256:' + 'c' * 64
    pods = {'items': [{'metadata': {'uid': 'pod-' + str(i), 'labels': {'pod-template-hash': 'current'},
                                   'ownerReferences': [{'kind': 'ReplicaSet', 'controller': True, 'uid': 'rs-current'}]},
                       'spec': {'containers': containers, 'volumes': volumes},
                       'status': {'phase': 'Running', 'conditions': [{'type': 'Ready', 'status': 'True'}],
                                  'containerStatuses': [{'name': 'controller', 'ready': True,
                                                        'imageID': 'docker-pullable://' + repo_digest}]}}
                      for i in range(2)]}
    return {'ROLLOUT': '0', 'DEPLOYMENT': json.dumps(deployment), 'RS': json.dumps({'items': [rs]}),
            'PODS': json.dumps(pods), 'CONTROLLER_CONFIG': config_digest,
            'PROOF': json.dumps({'status': {'id': config_digest, 'repoDigests': [repo_digest]}}),
            'CONFIGMAP': json.dumps({'data': {'controller-config.yaml': 'controller:\n  watchAllNamespaces: true\n'}})}


CONTROLLER_MOCKS = '''
ns=platform-system; controller=candidate; node=owned-control-plane; controller_config="$CONTROLLER_CONFIG"
kubectl() {
  case "$*" in
    *'rollout status'*) return "$ROLLOUT" ;;
    *'get deployment'*) printf '%s' "$DEPLOYMENT" ;;
    *'get configmap'*) printf '%s' "$CONFIGMAP" ;;
    *'get replicasets'*) printf '%s' "$RS" ;;
    *'get pods'*) printf '%s' "$PODS" ;;
    *) return 90 ;;
  esac
}
docker() {
  case "$*" in
    *'crictl inspecti'*) printf '%s' "$PROOF" ;;
    *) echo 'Unexpected fake Docker call' >&2; return 91 ;;
  esac
}
'''


class InputGuards(unittest.TestCase):
    def test_exact_version_engine_mode_and_identity_before_network(self):
        prefix = SCRIPT[:SCRIPT.index('ref="$CANDIDATE_SHA"')]
        values = dict(GITHUB_WORKSPACE='/unused', GITHUB_STEP_SUMMARY='/unused',
                      VERSION='v0.5.0', ENGINE='terraform', MODE='install',
                      EVIDENCE_RUN_ID='123', CANDIDATE_SHA='a' * 40,
                      ACCEPTED_MANIFEST_SHA256='b' * 64)
        for engine in ['terraform', 'tofu']:
            for mode in ['install', 'upgrade']:
                with self.subTest(engine=engine, mode=mode):
                    self.assertEqual(0, bash(prefix, {**values, 'ENGINE': engine, 'MODE': mode}).returncode)
        for key, bad in [('VERSION', 'v0.4.0'), ('VERSION', 'v0.5.1'), ('VERSION', 'v0.5.0; echo unsafe'),
                         ('ENGINE', 'aws'), ('MODE', 'publish'), ('EVIDENCE_RUN_ID', '../12'),
                         ('CANDIDATE_SHA', 'main'), ('ACCEPTED_MANIFEST_SHA256', 'b' * 63)]:
            with self.subTest(key=key, bad=bad):
                self.assertNotEqual(0, bash(prefix, {**values, key: bad}).returncode)

    def test_dispatch_permissions_and_four_jobs(self):
        import yaml
        flow = yaml.safe_load((ROOT / '.github/workflows/release-candidate.yml').read_text())
        self.assertEqual({'contents': 'read', 'actions': 'read'}, flow['permissions'])
        self.assertEqual({'workflow_dispatch'}, set(flow.get('on', flow.get(True))))
        job = flow['jobs']['acceptance']
        self.assertIn("inputs.version == 'v0.5.0'", job['if'])
        self.assertIn('refs/heads/test/v050-packaged-kind', job['if'])
        self.assertEqual(['terraform', 'tofu'], job['strategy']['matrix']['engine'])
        self.assertEqual(['install', 'upgrade'], job['strategy']['matrix']['mode'])
        self.assertTrue(all(step['with'].get('persist-credentials') is False
                            for step in job['steps'] if step.get('uses', '').startswith('actions/checkout@')))

    def test_no_build_or_publication_command(self):
        self.assertNotRegex(SCRIPT, r'\b(?:docker\s+(?:build|push)|buildx\s+build|helm\s+push|oras\s+(?:push|cp))\b')
        self.assertNotIn('--force-conflicts', SCRIPT)
        self.assertIn('bash .github/ci/release-bundle.sh load-local', SCRIPT)
        self.assertIn('bash .github/ci/release-bundle.sh check', SCRIPT)
        self.assertNotIn('enable_direct_output_aliases', SCRIPT)
        self.assertNotIn('sed -i', SCRIPT[:SCRIPT.index('register_native_approval_fixture()')])

    def test_verified_baseline_pins(self):
        pins = json.loads((ROOT / 'tests/acceptance/v050-published-baseline.json').read_text())
        self.assertEqual('v0.4.0', pins['version'])
        self.assertRegex(pins['source_sha'], r'^[a-f0-9]{40}$')
        self.assertRegex(pins['source_tree'], r'^[a-f0-9]{40}$')
        self.assertEqual(4, len(pins['artifacts']))
        for artifact in pins['artifacts'].values():
            self.assertRegex(artifact['digest'], r'^sha256:[a-f0-9]{64}$')

    def test_package_provenance_rejects_pr_wrong_sha_and_expired_artifact(self):
        run = {'repository': {'full_name': 'iacstack/iac-stack-controller'},
               'head_repository': {'full_name': 'iacstack/iac-stack-controller'},
               'head_sha': 'a' * 40, 'head_branch': 'test/release-homologation',
               'event': 'workflow_dispatch', 'conclusion': 'success',
               'path': '.github/workflows/release-candidate.yml'}
        jobs = {'jobs': [{'name': 'Package unpublished OCI bundle', 'conclusion': 'success'}]}
        artifacts = {'artifacts': [{'name': 'release-candidate-bundle', 'expired': False}]}
        prefix = SCRIPT[:SCRIPT.index('unset run')] + '\nfi\n'
        mocks = '''
git() { echo 0123456789012345678901234567890123456789; }
gh() {
  case "$*" in
    *'/jobs?'*) printf '%s' "$JOBS" ;;
    *'/artifacts?'*) printf '%s' "$ARTIFACTS" ;;
    *) printf '%s' "$RUN" ;;
  esac
}
'''
        env = dict(GITHUB_WORKSPACE='/unused', GITHUB_STEP_SUMMARY='/unused', VERSION='v0.5.0',
                   ENGINE='tofu', MODE='upgrade', EVIDENCE_RUN_ID='123',
                   CANDIDATE_SHA='a' * 40, ACCEPTED_MANIFEST_SHA256='b' * 64,
                   RUN=json.dumps(run), JOBS=json.dumps(jobs), ARTIFACTS=json.dumps(artifacts))
        self.assertEqual(0, bash(mocks + prefix, env).returncode)
        for key, value in [('event', 'pull_request'), ('head_sha', 'c' * 40),
                           ('head_branch', 'main'), ('conclusion', 'failure'),
                           ('path', '.github/workflows/other.yml')]:
            with self.subTest(key=key):
                self.assertNotEqual(0, bash(mocks + prefix, {**env, 'RUN': json.dumps({**run, key: value})}).returncode)
        for payload in [{'artifacts': []}, {'artifacts': artifacts['artifacts'] * 2},
                        {'artifacts': [{'name': 'release-candidate-bundle', 'expired': True}]}]:
            self.assertNotEqual(0, bash(mocks + prefix, {**env, 'ARTIFACTS': json.dumps(payload)}).returncode)


    def test_original_publisher_jobs_and_release_guard_are_preserved(self):
        # Literal publisher body from public main 4ee9429; only a trailing
        # separator newline before the additive acceptance job is excluded.
        workflow = (ROOT / '.github/workflows/release-candidate.yml').read_text()
        publishers = workflow.split('\njobs:\n', 1)[1].split('\n  acceptance:\n', 1)[0].rstrip('\n')
        self.assertEqual('7565feaccde4e1ce13d7c251926808440ec4867e29f4e3a34b8438549def7d27', hashlib.sha256(publishers.encode()).hexdigest())
        self.assertIn('python3 scripts/check-license.py --release', publishers)


class OCIIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'blobs/sha256').mkdir(parents=True)
        self.config = self.blob({'os': 'linux', 'architecture': 'amd64'})
        self.layer = self.blob(b'layer fixture')
        self.manifest = self.blob({'config': self.config, 'layers': [self.layer]})
        self.index = {'manifests': [self.manifest]}
        self.save()

    def blob(self, value):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        digest = hashlib.sha256(data).hexdigest()
        (self.root / 'blobs/sha256' / digest).write_bytes(data)
        return {'digest': 'sha256:' + digest}

    def save(self):
        (self.root / 'index.json').write_text(json.dumps(self.index))

    def run_config(self):
        return bash(function('oci_config_digest') + '\noci_config_digest "$LAYOUT"', {'LAYOUT': str(self.root)})

    def test_exact_config_and_attestation_index(self):
        direct = self.run_config()
        self.assertEqual(0, direct.returncode, direct.stderr)
        self.assertEqual(self.config['digest'], direct.stdout.strip())
        child = {**self.manifest, 'platform': {'os': 'linux', 'architecture': 'amd64'}}
        self.index = {'manifests': [self.blob({'manifests': [child,
            {'digest': 'sha256:' + '0' * 64, 'platform': {'os': 'unknown', 'architecture': 'unknown'}}]})]}
        self.save()
        self.assertEqual(self.config['digest'], self.run_config().stdout.strip())

    def test_tampered_root_config_or_layer_rejected(self):
        for desc in [self.manifest, self.config, self.layer]:
            with self.subTest(digest=desc['digest']):
                path = self.root / 'blobs/sha256' / desc['digest'][7:]
                before = path.read_bytes()
                path.write_bytes(b'tampered')
                self.assertNotEqual(0, self.run_config().returncode)
                path.write_bytes(before)

    def test_wrong_platform_and_ambiguous_or_missing_platform_rejected(self):
        for platforms in [['arm64'], [], ['amd64', 'amd64']]:
            with self.subTest(platforms=platforms):
                descriptors = [{**self.manifest, 'platform': {'os': 'linux', 'architecture': p}} for p in platforms]
                self.index = {'manifests': [self.blob({'manifests': descriptors})]}
                self.save()
                self.assertNotEqual(0, self.run_config().returncode)

    def test_missing_duplicate_and_path_escape_roots_rejected(self):
        for roots in [[], [self.manifest, self.manifest], [{'digest': '../../outside'}], [{'digest': 'sha256:' + '0' * 64}]]:
            with self.subTest(roots=roots):
                self.index = {'manifests': roots}
                self.save()
                self.assertNotEqual(0, self.run_config().returncode)


class DockerSaveIdentity(unittest.TestCase):
    def fixture(self, *, gzip_layer=False, bad_layer=False, bad_config=False):
        raw = b'actual rootfs layer fixture'
        layer = gzip.compress(raw) if gzip_layer else raw
        config = json.dumps({'rootfs': {'diff_ids': ['sha256:' + hashlib.sha256(raw).hexdigest()]}}).encode()
        expected = 'sha256:' + hashlib.sha256(config).hexdigest()
        if bad_config:
            config = json.dumps({'rootfs': {'diff_ids': ['sha256:' + hashlib.sha256(raw).hexdigest()]}, 'tampered': True}).encode()
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w') as tar:
            members = {'manifest.json': json.dumps([{'Config': 'config.json', 'Layers': ['layer.tar']}]).encode(),
                       'config.json': config, 'layer.tar': b'corrupt layer' if bad_layer else layer}
            for name, value in members.items():
                member = tarfile.TarInfo(name)
                member.size = len(value)
                tar.addfile(member, io.BytesIO(value))
        return data.getvalue(), expected

    def run_saved(self, **options):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'actual-save.tar'
            data, expected = self.fixture(**options)
            archive.write_bytes(data)
            body = function('verify_saved_config') + '\nactual="$(verify_saved_config "$ARCHIVE")"\n[[ "$actual" == "$EXPECTED" ]]'
            return bash(body, {'ARCHIVE': str(archive), 'EXPECTED': expected})

    def test_actual_config_without_inspect_id_assumption(self):
        self.assertEqual(0, self.run_saved().returncode)
        self.assertEqual(0, self.run_saved(gzip_layer=True).returncode)
        self.assertNotIn("--format '{{.Id}}'", SCRIPT)

    def test_changed_config_or_layer_is_rejected(self):
        self.assertNotEqual(0, self.run_saved(bad_config=True).returncode)
        self.assertNotEqual(0, self.run_saved(bad_layer=True).returncode)


class TeardownOwnership(unittest.TestCase):
    def scenario(self, *, foreign=False, busy=False, leftover_volume=False, incoming=0,
                 volume_api_error=False, container_api_error=False, missing_mount=False,
                 node_gone=False, prior_receipt=False):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            work = path / 'owned-work'
            work.mkdir()
            if prior_receipt:
                (work / 'kind-owner.json').write_text(json.dumps([{'id': 'exact-container-id',
                    'name': '/owned-control-plane', 'volumes': ['anonymous-actual-volume']}]))
            owner = 'acceptance:owned'
            nodes = [{'Name': '/foreign' if foreign else '/owned-control-plane',
                      'Id': 'exact-container-id',
                      'Mounts': [] if missing_mount else [{'Type': 'volume', 'Name': 'anonymous-actual-volume', 'Destination': '/var'}],
                      'Config': {'Labels': {'io.x-k8s.kind.cluster': 'owned'}},
                      'NetworkSettings': {'Networks': {'owned': {}}}}]
            network = [{'Labels': {'io.iacstack.acceptance.owner': owner},
                        'Containers': {'foreign': {}} if busy else {}}]
            (path / 'nodes.json').write_text(json.dumps(nodes))
            (path / 'network.json').write_text(json.dumps(network))
            prelude = r'''
cluster=owned; node=owned-control-plane; owner=acceptance:owned
cluster_started=true; network_id=exact-network-id; cli_container=""
work="$FIXTURE/owned-work"; KUBECONFIG="$work/missing"; GITHUB_STEP_SUMMARY="$FIXTURE/summary"
docker() {
  case "$1 $2" in
    'ps -aq') [[ "$NODE_GONE" == true || -e "$FIXTURE/deleted" ]] || echo exact-container-id ;;
    'inspect exact-container-id') cat "$FIXTURE/nodes.json" ;;
    'container ls') [[ "$CONTAINER_ERROR" == false ]] || return 17
                    [[ "$NODE_GONE" == true || -e "$FIXTURE/deleted" ]] || echo exact-container-id ;;
    'volume ls') [[ "$VOLUME_ERROR" == false ]] || return 17
                 [[ "$LEFTOVER" == false ]] || echo anonymous-actual-volume ;;
    'network inspect') cat "$FIXTURE/network.json" ;;
    'network rm') echo "$3" > "$FIXTURE/network-removed" ;;
    *) echo "Unexpected Docker invocation" >&2; return 91 ;;
  esac
}
kind() {
  case "$1 $2" in
    'delete cluster') touch "$FIXTURE/deleted" ;;
    'get clusters') : ;;
    *) return 92 ;;
  esac
}
'''
            # cleanup captures the original exit code; disable errexit solely
            # around that synthetic incoming failure, inside this fixture shell.
            result = bash(prelude + function('capture_kind_ownership') + '\n' + function('assert_kind_absence') + '\n' +
                          function('cleanup') + f'\nset +e\n(exit {incoming})\ncleanup',
                          {'FIXTURE': td, 'LEFTOVER': str(leftover_volume).lower(),
                           'VOLUME_ERROR': str(volume_api_error).lower(), 'CONTAINER_ERROR': str(container_api_error).lower(),
                           'NODE_GONE': str(node_gone).lower()})
            result.summary = (path / 'summary').read_text() if (path / 'summary').exists() else ''
            return result, (path / 'deleted').exists(), (path / 'network-removed').exists()

    def test_exact_owned_cleanup(self):
        result, deleted, removed = self.scenario()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(deleted and removed)

    def test_foreign_node_not_deleted(self):
        result, deleted, _ = self.scenario(foreign=True, busy=True)
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(deleted)

    def test_busy_network_not_removed(self):
        result, _, removed = self.scenario(busy=True)
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(removed)

    def test_remaining_volume_fails_and_original_failure_preserved(self):
        self.assertNotEqual(0, self.scenario(leftover_volume=True)[0].returncode)
        self.assertEqual(7, self.scenario(incoming=7)[0].returncode)

    def test_anonymous_mount_leftover_is_not_guessed_node_volume(self):
        result, deleted, _ = self.scenario(leftover_volume=True)
        self.assertTrue(deleted)
        self.assertNotEqual(0, result.returncode)
        self.assertIn('actual mounted volume remains', result.stderr)
        self.assertNotIn('actual mounted volumes teardown: PASS', result.summary)

    def test_failed_success_listing_is_not_absence(self):
        for key in ['volume_api_error', 'container_api_error']:
            with self.subTest(api=key):
                result, deleted, _ = self.scenario(**{key: True})
                self.assertTrue(deleted)
                self.assertNotEqual(0, result.returncode)
                self.assertNotIn('actual mounted volumes teardown: PASS', result.summary)

    def test_missing_actual_mount_proof_refuses_delete(self):
        result, deleted, _ = self.scenario(missing_mount=True)
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(deleted)

    def test_node_gone_without_prior_receipt_is_unknown_even_if_listings_empty(self):
        for leftover in [False, True]:
            with self.subTest(anonymous_volume=leftover):
                result, deleted, _ = self.scenario(node_gone=True, leftover_volume=leftover)
                self.assertNotEqual(0, result.returncode)
                self.assertFalse(deleted)
                self.assertIn('UNKNOWN Kind ownership', result.stderr)
                self.assertNotIn('actual mounted volumes teardown: PASS', result.summary)

    def test_node_already_gone_requires_positive_prior_mount_receipt(self):
        result, _, _ = self.scenario(node_gone=True, prior_receipt=True)
        self.assertEqual(0, result.returncode, result.stderr)
        result, _, _ = self.scenario(node_gone=True, prior_receipt=True, leftover_volume=True)
        self.assertNotEqual(0, result.returncode)


class RuntimeAssertions(unittest.TestCase):
    def test_only_new_continuous_default_is_normalized(self):
        spec = {'sourceRef': {'version': 'a' * 40}, 'inputs': {'message': 'before'},
                'reconciliation': {'driftCheckInterval': '24h'}}
        body = 'stack() { printf "%s" "$STACK"; }\n' + function('legacy_definition') + '\nlegacy_definition'
        original = bash(body, {'STACK': json.dumps({'spec': spec})})
        modern = json.loads(json.dumps(spec))
        modern['reconciliation']['mode'] = 'Continuous'
        self.assertEqual(original.stdout, bash(body, {'STACK': json.dumps({'spec': modern})}).stdout)
        modern['inputs']['message'] = 'changed'
        self.assertNotEqual(original.stdout, bash(body, {'STACK': json.dumps({'spec': modern})}).stdout)
        modern['reconciliation']['mode'] = 'OnDemand'
        self.assertNotEqual(0, bash(body, {'STACK': json.dumps({'spec': modern})}).returncode)

    def test_readiness_defaults_fail_even_when_caller_uses_or(self):
        body = CONTROLLER_MOCKS + function('check_controller_pod') + '\ncheck_controller_pod || exit 99'
        env = controller_fixture()
        deployment = json.loads(env['DEPLOYMENT'])
        self.assertEqual(0, bash(body, env).returncode)
        self.assertNotEqual(0, bash(body, {**env, 'ROLLOUT': '1'}).returncode)
        self.assertNotEqual(0, bash(body, {**env, 'CONFIGMAP': json.dumps({'data': {'controller-config.yaml':
                            'controller:\n  watchAllNamespaces: false\n'}})}).returncode)
        for path in [('spec', 'replicas'), ('status', 'readyReplicas')]:
            changed = json.loads(json.dumps(deployment))
            changed[path[0]][path[1]] = 1
            self.assertNotEqual(0, bash(body, {**env, 'DEPLOYMENT': json.dumps(changed)}).returncode)

    def test_wrong_deployment_image_and_unrelated_candidate_pod_rejected(self):
        env = controller_fixture()
        deployment = json.loads(env['DEPLOYMENT'])
        deployment['spec']['template']['spec']['containers'][0]['image'] = 'wrong-deployment-image'
        pods = json.loads(env['PODS'])
        pods['items'] = [pods['items'][0]]
        pods['items'][0]['metadata']['ownerReferences'][0]['uid'] = 'foreign-rs'
        body = CONTROLLER_MOCKS + function('check_controller_pod') + '\ncheck_controller_pod || exit 99'
        self.assertNotEqual(0, bash(body, {**env, 'DEPLOYMENT': json.dumps(deployment), 'PODS': json.dumps(pods)}).returncode)

    def test_owned_two_pods_required_and_stale_or_wrong_runtime_rejected(self):
        env = controller_fixture()
        body = CONTROLLER_MOCKS + function('check_controller_pod') + '\ncheck_controller_pod || exit 99'
        cases = []
        pods = json.loads(env['PODS'])
        pods['items'] = pods['items'][:1]
        cases.append({'PODS': json.dumps(pods)})
        for mutation in ['owner', 'hash', 'config', 'image', 'runtime-id', 'not-ready', 'deleted']:
            pods = json.loads(env['PODS'])
            pod = pods['items'][0]
            if mutation == 'owner': pod['metadata']['ownerReferences'][0]['uid'] = 'foreign-rs'
            elif mutation == 'hash': pod['metadata']['labels']['pod-template-hash'] = 'old'
            elif mutation == 'config': pod['spec']['volumes'][0]['configMap']['name'] = 'old-config'
            elif mutation == 'image': pod['spec']['containers'][0]['image'] = 'wrong-image'
            elif mutation == 'runtime-id': pod['status']['containerStatuses'][0]['imageID'] = 'sha256:unexpected'
            elif mutation == 'not-ready': pod['status']['containerStatuses'][0]['ready'] = False
            else: pod['metadata']['deletionTimestamp'] = '2026-12-23T00:00:00Z'
            cases.append({'PODS': json.dumps(pods)})
        for mutation in ['revision', 'owner']:
            rs = json.loads(env['RS'])
            if mutation == 'revision': rs['items'][0]['metadata']['annotations']['deployment.kubernetes.io/revision'] = 'old'
            else: rs['items'][0]['metadata']['ownerReferences'][0]['uid'] = 'foreign-deployment'
            cases.append({'RS': json.dumps(rs)})
        cases.append({'PROOF': json.dumps({'status': {'id': 'sha256:wrong-config'}})})
        for i, changed in enumerate(cases):
            with self.subTest(case=i):
                self.assertNotEqual(0, bash(body, {**env, **changed}).returncode)

    def test_helm_field_ownership_does_not_accept_other_managers(self):
        body = 'kubectl() { printf "%s" "$CRD"; }\n' + function('assert_helm_crd_ownership') + '\nassert_helm_crd_ownership'
        for manager, operation, owns_versions, expected in [('helm', 'Apply', True, 0), ('helm', 'Update', True, 0),
                ('kubectl', 'Apply', True, 1), ('helm', 'Apply', False, 1)]:
            fields = {'f:spec': {'f:versions': {}} if owns_versions else {}}
            crd = {'metadata': {'managedFields': [{'manager': manager, 'operation': operation, 'fieldsV1': fields}]}}
            self.assertEqual(expected, int(bash(body, {'CRD': json.dumps(crd)}).returncode != 0))

    def test_rejection_requires_positive_skipped_apply_and_terminal_workflow(self):
        match = re.search(r"approval_workflow \| jq -e '(.*?)' >/dev/null",
                          function('reject_native_gate'), re.S)
        self.assertIsNotNone(match)
        predicate = match.group(1)
        wf = {'status': {'phase': 'Succeeded', 'nodes': {'branch': {
            'displayName': 'apply-approved', 'phase': 'Skipped'}}}}
        body = 'printf "%s" "$WF" | jq -e "$PREDICATE" >/dev/null'
        env = {'PREDICATE': predicate, 'WF': json.dumps(wf)}
        self.assertEqual(0, bash(body, env).returncode)
        for changed in [
            {'status': {'phase': 'Succeeded', 'nodes': {}}},
            {'status': {'phase': 'Running', 'nodes': wf['status']['nodes']}},
            {'status': {'phase': 'Succeeded', 'nodes': {**wf['status']['nodes'],
                'apply': {'displayName': 'apply', 'phase': 'Succeeded'}}}},
        ]:
            self.assertNotEqual(0, bash(body, {**env, 'WF': json.dumps(changed)}).returncode)

    def test_backend_held_lock_rejected(self):
        for spec, annotations, expected in [({}, {}, 0), ({'holderIdentity': 'active'}, {}, 1),
                                             ({}, {'app.terraform.io/lock-info': 'active'}, 1)]:
            payload = json.dumps({'items': [{'metadata': {'name': 'lock-tfstate-x', 'annotations': annotations}, 'spec': spec}]})
            body = 'kubectl() { printf "%s" "$PAYLOAD"; }\n' + function('assert_no_state_lock') + '\nassert_no_state_lock'
            self.assertEqual(expected, int(bash(body, {'PAYLOAD': payload}).returncode != 0))

    def test_pending_gate_identity_and_missing_gate(self):
        stack = {'metadata': {'uid': 'stack-1'}, 'status': {'execution': {'phase': 'Waiting', 'sequence': 1,
                 'workflow': 'review', 'workflowUID': 'workflow-1'}}}
        wf = {'metadata': {'uid': 'workflow-1', 'name': 'review'}, 'status': {'nodes': {'gate': {
            'type': 'Suspend', 'displayName': 'approval', 'phase': 'Running', 'id': 'node-1', 'startedAt': '2026-12-23T00:00:00Z'}}}}
        wf['status']['nodes']['plan'] = {'displayName': 'plan', 'phase': 'Succeeded',
            'outputs': {'parameters': [{'name': 'plan-token', 'value': 'saved-plan-id'}]}}
        body = 'approval_stack() { printf "%s" "$STACK"; }\napproval_workflow() { printf "%s" "$WF"; }\n' + function('native_gate_snapshot') + '\nnative_gate_snapshot'
        first = bash(body, {'STACK': json.dumps(stack), 'WF': json.dumps(wf)})
        self.assertEqual(0, first.returncode, first.stderr)
        wf['metadata']['uid'] = 'replacement'
        self.assertNotEqual(0, bash(body, {'STACK': json.dumps(stack), 'WF': json.dumps(wf)}).returncode)
        wf['metadata']['uid'] = 'workflow-1'
        wf['status']['nodes']['plan']['outputs']['parameters'][0]['value'] = 'changed-plan-id'
        self.assertNotEqual(first.stdout, bash(body, {'STACK': json.dumps(stack), 'WF': json.dumps(wf)}).stdout)
        wf['status']['nodes'] = {}
        self.assertNotEqual(0, bash(body, {'STACK': json.dumps(stack), 'WF': json.dumps(wf)}).returncode)

    def test_controller_defaults_command_includes_digest_and_no_override(self):
        body = 'helm() { printf "%s\\n" "$@"; }\nns=test; example=/unused\n' + function('install_chart')
        result = bash(body + '\ninstall_chart install /chart ghcr.io/controller v0.4.0 IfNotPresent sha256:exact')
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('image.digest=sha256:exact', result.stdout)
        self.assertNotIn('replicaCount=', result.stdout)
        self.assertNotIn('watchAllNamespaces=', result.stdout)
        self.assertNotIn('\n+ ', result.stdout)


if __name__ == '__main__':
    unittest.main()

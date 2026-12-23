#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline same-bundle/run binding and pre-approval transport boundaries."""
import copy
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('one_run', ROOT / '.github/ci/release-one-run.py')
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


class OneRun(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bundle = self.root / 'bundle'
        self.bundle.mkdir()
        self.env = dict(GITHUB_REPOSITORY=M.REPO, GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF='refs/heads/main',
            GITHUB_WORKFLOW_REF=M.WORKFLOW, GITHUB_JOB='verified_package', GITHUB_WORKFLOW_SHA='a' * 40,
            GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='1', RUNNER_TEMP=str(self.root), BUNDLE=str(self.bundle),
            GITHUB_STEP_SUMMARY=str(self.root / 'summary.md'))
        self.patch = patch.dict(os.environ, self.env, clear=True)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.manifest = dict(source_sha=M.SOURCE, source_tree=M.TREE, version=M.VERSION, kind_run_id='51326138605',
            control_plane_sha='a' * 40, digests={'controller': 'sha256:' + 'b' * 64})
        (self.bundle / 'manifest.json').write_text(json.dumps(self.manifest))

    def receipt(self):
        return dict(status='PASS', nativeExit=0, assertionsComplete=True, cleanupComplete=True, engine='terraform', mode='install',
            candidateSHA=M.SOURCE, sourceTree=M.TREE, bundleManifestSHA256=M.sha(self.bundle / 'manifest.json'),
            controlPlaneSHA='a' * 40, currentWorkflowRunID='123', currentWorkflowRunAttempt='1', job='verified_package')

    def test_failed_missing_cleanup_or_different_artifacts_never_count_as_acceptance(self):
        value = self.receipt()
        M.check_case(value, 'terraform', 'install', M.common(self.bundle))
        changes = {'nativeExit': 1, 'assertionsComplete': False, 'cleanupComplete': False, 'candidateSHA': 'c' * 40,
                   'sourceTree': 'c' * 40, 'controlPlaneSHA': 'c' * 40, 'currentWorkflowRunID': '122',
                   'currentWorkflowRunAttempt': '2', 'bundleManifestSHA256': 'c' * 64, 'mode': 'upgrade'}
        for key, changed in changes.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                M.check_case(dict(value, **{key: changed}), 'terraform', 'install', M.common(self.bundle))

    def test_private_binding_preserves_both_sources_and_rejects_symlinks(self):
        (self.bundle / 'fixture-oci').write_bytes(b'not a distributed test artifact')
        M.bind()
        proof = M.read(self.root / 'release-evidence/producer-binding.json')
        self.assertEqual(M.SOURCE, proof['product_sha'])
        self.assertEqual('a' * 40, proof['control_plane_sha'])
        self.assertEqual(M.sha(self.bundle / 'manifest.json'), proof['manifest_sha256'])
        self.assertTrue(all(path.stat().st_mode & 0o222 == 0 for path in self.bundle.rglob('*') if path.is_file()))
        self.assertEqual(0, (self.root / 'release-evidence/producer-files.json').stat().st_mode & 0o222)
        self.assertEqual(0, (self.root / 'release-evidence/producer-binding.json').stat().st_mode & 0o222)
        (self.bundle / 'linked').symlink_to(self.bundle / 'fixture-oci')
        with self.assertRaisesRegex(ValueError, 'Linked'):
            M.bind()

    def test_control_plane_cannot_be_confused_with_the_product(self):
        altered = dict(self.manifest, control_plane_sha=M.SOURCE)
        (self.bundle / 'manifest.json').write_text(json.dumps(altered))
        with self.assertRaises(ValueError):
            M.manifest(self.bundle)

    def test_pending_request_never_changes_itself_into_approval(self):
        self.manifest.update(upstream_sources={'source_index_sha256': 'c' * 64}, source_archive_sha256='d' * 64, source_oci_digest='sha256:' + 'e' * 64)
        (self.bundle / 'manifest.json').write_text(json.dumps(self.manifest))
        for name in ['release-acceptance.json', 'release-security.json', 'upstream-source-verification.json', 'source-correspondence.json']:
            (self.bundle / name).write_text(json.dumps({'checks': {'security': {'status': 'PASS'}}}))
        (self.bundle / 'source-publication-proof.json').write_text(json.dumps(dict(status='PASS', anonymousRead=True, sourceOnlyPolicySHA256='f' * 64)))
        before = M.sha(self.bundle / 'manifest.json')
        M.review_request()
        request = M.read(self.root / 'release-evidence/approval-request.json')
        self.assertEqual('pending', request['status'])
        self.assertTrue(request['unresolved'])
        self.assertEqual(before, M.sha(self.bundle / 'manifest.json'))
        self.assertFalse((self.bundle / 'artifact-review.json').exists())

    def test_trivy_receives_the_verified_oci_directory_not_a_docker_archive(self):
        layout = self.bundle / 'controller'
        blobs = layout / 'blobs/sha256'
        blobs.mkdir(parents=True)
        body = b'{"schemaVersion":2}'
        digest = M.hashlib.sha256(body).hexdigest()
        (blobs / digest).write_bytes(body)
        (layout / 'oci-layout').write_text('{"imageLayoutVersion":"1.0.0"}')
        (layout / 'index.json').write_text(json.dumps({'manifests': [{'digest': 'sha256:' + digest}]}))
        self.manifest['digests']['controller'] = 'sha256:' + digest
        (self.bundle / 'manifest.json').write_text(json.dumps(self.manifest))
        archive, trivy = self.root / 'trivy-release.tar.gz', self.root / 'trivy'
        archive.write_bytes(b'isolated pinned-release fixture')
        trivy.write_bytes(b'not executed')
        def scanner(args):
            source = Path(args[args.index('--input') + 1])
            self.assertEqual(layout, source)
            self.assertTrue(source.is_dir())
            self.assertEqual(M.VERSION, self.manifest['version'])
            Path(args[args.index('--output') + 1]).write_text(json.dumps({'SchemaVersion': 2, 'Results': [{'Vulnerabilities': []}]}))
        with patch.object(M, 'TRIVY_ARCHIVE', M.sha(archive)), \
             patch.object(M.subprocess, 'check_output', return_value='Version: 0.76.2\n'), \
             patch.object(M, 'run', side_effect=scanner):
            M.scan(trivy, archive)
        result = M.read(self.bundle / 'release-security.json')
        self.assertEqual(0, result['images']['controller']['critical'])
        self.assertEqual(0, result['images']['controller']['highFixable'])

    def test_missing_main_review_times_out_without_creating_an_approval(self):
        missing = subprocess.CompletedProcess([], 1, '', 'HTTP 404')
        with patch.object(M.subprocess, 'run', return_value=missing), self.assertRaisesRegex(ValueError, 'pending'):
            M.wait_review(ROOT, 0)
        self.assertFalse((self.bundle / 'artifact-review.json').exists())

    def test_current_run_uses_a_real_successful_job_not_a_fabricated_run_completion(self):
        os.environ['GITHUB_JOB'] = 'promote_verified'
        current = dict(id=123, run_attempt=1, event='workflow_dispatch', head_branch='main', head_sha='a' * 40,
            head_repository={'full_name': M.REPO}, path='.github/workflows/release-candidate.yml', status='in_progress', conclusion=None)
        job = dict(name='Build, verify and publish approved source', status='completed', conclusion='success', run_attempt=1)
        with patch.object(M, 'gh_json', return_value=current), patch.object(M.subprocess, 'check_output', return_value=json.dumps([{'jobs': [job]}])):
            M.verify_producer()
        for bad in [dict(job, conclusion='skipped'), dict(job, status='in_progress'), dict(job, run_attempt=2)]:
            with patch.object(M, 'gh_json', return_value=current), patch.object(M.subprocess, 'check_output', return_value=json.dumps([{'jobs': [bad]}])), self.assertRaises(ValueError):
                M.verify_producer()
        with patch.object(M, 'gh_json', return_value=dict(current, status='completed', conclusion='success')), self.assertRaises(ValueError):
            M.verify_producer()

    def test_retry_requires_actual_successful_original_producer_and_exact_artifact(self):
        os.environ.update(GITHUB_JOB='promote_verified', IACSTACK_PROMOTION_MODE='approved-producer',
                          PRODUCER_RUN_ID='122', PRODUCER_RUN_ATTEMPT='2', ACCEPTED_MANIFEST_SHA256='c' * 64)
        event = self.root / 'event.json'
        event.write_text(json.dumps(dict(inputs=dict(operation='promote-verified', version=M.VERSION,
            evidence_run_id='122', producer_run_attempt='2', accepted_manifest_sha256='c' * 64))))
        os.environ['GITHUB_EVENT_PATH'] = str(event)
        current = dict(id=123, run_attempt=1, event='workflow_dispatch', head_branch='main', head_sha='a' * 40,
            head_repository={'full_name': M.REPO}, repository={'full_name': M.REPO},
            path='.github/workflows/release-candidate.yml', status='in_progress', conclusion=None)
        original = dict(current, id=122, run_attempt=2, head_sha='b' * 40, status='completed', conclusion='failure')
        jobs = [dict(name='Build, verify and publish approved source', status='completed', conclusion='success', run_attempt=2),
                dict(name='Promote verified OCI bundle to GHCR', status='completed', conclusion='failure', run_attempt=2)]
        artifacts = [dict(name='release-candidate-bundle-2', expired=False, workflow_run=dict(id=122, head_sha='b' * 40))]
        def check(run=original, joblist=jobs, artifactlist=artifacts, relation='ahead'):
            def api(endpoint):
                self.assertTrue(endpoint.startswith('repos/' + M.REPO + '/'))
                endpoint = endpoint.removeprefix('repos/' + M.REPO + '/')
                if endpoint == 'actions/runs/123': return current
                if endpoint == 'actions/runs/122': return run
                self.assertEqual('compare/' + 'b' * 40 + '...' + 'a' * 40, endpoint)
                return dict(status=relation)
            def output(args, **options):
                endpoint = args[-1]
                self.assertIn('/actions/runs/122/', endpoint)
                return json.dumps([dict(jobs=joblist)] if '/jobs?' in endpoint else [dict(artifacts=artifactlist)])
            with patch.object(M, 'gh_json', side_effect=api), patch.object(M.subprocess, 'check_output', side_effect=output):
                return M.verify_producer()
        self.assertEqual(dict(runID='122', runAttempt='2', workflowSHA='b' * 40), check())
        failures = [dict(run=dict(original, run_attempt=1)), dict(run=dict(original, conclusion='cancelled')),
                    dict(joblist=[dict(jobs[0], conclusion='failure'), jobs[1]]),
                    dict(joblist=[jobs[0], dict(jobs[1], name='Security')]),
                    dict(joblist=jobs + [dict(jobs[1], name='Unknown job', conclusion='cancelled')]),
                    dict(artifactlist=[dict(artifacts[0], expired=True)]), dict(artifactlist=artifacts * 2),
                    dict(artifactlist=[dict(artifacts[0], workflow_run=dict(id=121, head_sha='b' * 40))]),
                    dict(relation='diverged')]
        for changes in failures:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check(**changes)
        os.environ['ACCEPTED_MANIFEST_SHA256'] = 'd' * 64
        with self.assertRaises(ValueError):
            check()

    def test_retry_promotion_receipt_preserves_original_control_and_records_current_execution(self):
        original = dict(self.manifest, control_plane_sha='b' * 40)
        (self.bundle / 'manifest.json').write_text(json.dumps(original))
        before = (self.bundle / 'manifest.json').read_bytes()
        script = (ROOT / '.github/ci/promote-verified-bundle.sh').read_text()
        command = 'jq --arg main' + script.rsplit('\njq --arg main', 1)[1].split('\nrm --', 1)[0]
        promotion = self.root / 'promotion.json'
        env = dict(os.environ, producer=json.dumps(dict(runID='122', runAttempt='2', workflowSHA='b' * 40)),
                   source_delivery='{}', ACCEPTANCE_URL='https://github.com/' + M.REPO + '/actions/runs/123',
                   ACCEPTED_MANIFEST_SHA256=M.sha(self.bundle / 'manifest.json'), PROMOTION=str(promotion))
        result = subprocess.run(['bash', '-c', command], env=env, capture_output=True, text=True)
        self.assertEqual(0, result.returncode, result.stderr)
        value = json.loads(promotion.read_text())
        self.assertEqual('b' * 40, value['control_plane_sha'])
        self.assertEqual('a' * 40, value['promotion_workflow_sha'])
        self.assertEqual('a' * 40, value['main_sha'])
        self.assertEqual('122', value['candidate_run_id'])
        self.assertEqual('2', value['run_attempt'])
        self.assertEqual('123', value['promotion_run_id'])
        self.assertEqual('1', value['promotion_run_attempt'])
        self.assertEqual(before, (self.bundle / 'manifest.json').read_bytes())
        self.assertIn('oras cp --to-registry-config', script)
        self.assertNotIn('oras cp --registry-config', script)
        self.assertIn('--producer-run-id "$PRODUCER_RUN_ID" --producer-run-attempt "$PRODUCER_RUN_ATTEMPT"', script)

    def test_all_four_cluster_aliases_fit_kind_and_node_hostname_bounds(self):
        script = (ROOT / '.github/ci/accept-packaged-candidate.sh').read_text()
        assignment = next(line for line in script.splitlines() if line.startswith('cluster='))
        for engine, mode, _ in M.CASES:
            with self.subTest(engine=engine, mode=mode):
                env = dict(os.environ, GITHUB_RUN_ID='12345678901', GITHUB_RUN_ATTEMPT='1',
                           ENGINE=engine, MODE=mode, suffix='abcdefghij')
                cluster = subprocess.check_output(['bash', '-c', assignment + '\nprintf %s "$cluster"'], env=env, text=True)
                self.assertLessEqual(len(cluster), 50)
                self.assertLessEqual(len(cluster + '-control-plane'), 64)
                self.assertIn(engine + '-' + mode, cluster)

    def test_failed_acceptance_exports_only_the_fixed_trap_message_and_case(self):
        output = io.StringIO()
        def failed(args, **options):
            options['stdout'].write(b'SENSITIVE_SENTINEL plan/state not for public output\n'
                b'Acceptance assertion failed at script line 167 (exit 1)\n'
                b'Acceptance assertion failed at script line 168 (exit 999)\n')
            raise subprocess.CalledProcessError(1, args)
        with patch.object(M, 'run', side_effect=failed), contextlib.redirect_stderr(output), \
             self.assertRaises(subprocess.CalledProcessError):
            M.accept(ROOT)
        self.assertEqual('Acceptance terraform/install: Acceptance assertion failed at script line 167 (exit 1)\n', output.getvalue())
        self.assertNotIn('SENSITIVE_SENTINEL', output.getvalue())
        self.assertIn('SENSITIVE_SENTINEL', (self.root / 'release-evidence/private-terraform-install.log').read_text())

    def test_quickstart_branch_is_pinned_before_apply_and_resolved_sha_stays_required(self):
        script = (ROOT / '.github/ci/accept-packaged-candidate.sh').read_text()
        function = 'create_stack() {' + script.split('create_stack() {', 1)[1].split('\nwait_result() {', 1)[0]
        example = self.root / 'example'
        example.mkdir()
        (example / 'stack.yaml').write_text('spec:\n  sourceRef:\n    version: main\n')
        fake = r'''set -euo pipefail
git() {
  [[ "$*" == '-c credential.helper= ls-remote --exit-code https://github.com/iacstack/iac-stack-controller.git refs/heads/test/release-homologation' ]] || return 65
  printf 'remote\n' >> "$events"
  [[ "$remote_mode" != missing ]] || return 2
  printf '%s\trefs/heads/test/release-homologation\n' "$remote_sha"
}
kubectl() { printf 'apply\n' >> "$events"; cat > "$rendered"; }
wait_result() { [[ "$1" == 0 ]]; }
stack() { printf '{"status":{"resolvedSource":{"reference":"%s"}}}' "$resolved_sha"; }
assert_no_state_lock() { return 0; }
configmap() { printf '{"data":{"message":"Hello from IaCStack"}}'; }
'''
        for case, remote, resolved, succeeds in [('valid', M.SOURCE, M.SOURCE, True),
                ('moved', 'b' * 40, M.SOURCE, False), ('missing', M.SOURCE, M.SOURCE, False),
                ('wrong-resolution', M.SOURCE, 'b' * 40, False)]:
            with self.subTest(case=case):
                events, rendered = self.root / (case + '.events'), self.root / (case + '.yaml')
                env = dict(os.environ, ref=M.SOURCE, example=str(example), events=str(events), rendered=str(rendered),
                           remote_mode=case, remote_sha=remote, resolved_sha=resolved)
                result = subprocess.run(['bash', '-c', fake + function + '\ncreate_stack'], env=env,
                                        capture_output=True, text=True)
                self.assertEqual(succeeds, result.returncode == 0, result.stderr)
                self.assertEqual(['remote'] if case in ('moved', 'missing') else ['remote', 'apply'], events.read_text().splitlines())
                if rendered.exists():
                    self.assertIn('version: test/release-homologation', rendered.read_text())
                    self.assertIn('driftCheckInterval: 24h', rendered.read_text())
                    self.assertNotIn('version: ' + M.SOURCE, rendered.read_text())

    def test_failed_acceptance_status_exports_only_closed_values(self):
        output = io.StringIO()
        status = dict(execution=dict(result='Failed', reason='ExecutionFailed', sequence=1, message='SECRET_SENTINEL'),
                      conditions=[dict(type='Ready', status='False', reason='ExecutionFailed', message='SECRET_SENTINEL'),
                                  dict(type='SECRET_SENTINEL', status='True', reason='SECRET_SENTINEL')])
        def failed(args, **options):
            options['stdout'].write((json.dumps(status) + '\n' + json.dumps(dict(execution=dict(reason='SECRET_SENTINEL'), conditions=[])) + '\n').encode())
            raise subprocess.CalledProcessError(1, args)
        with patch.object(M, 'run', side_effect=failed), contextlib.redirect_stderr(output), self.assertRaises(subprocess.CalledProcessError):
            M.accept(ROOT)
        public = output.getvalue()
        self.assertTrue(public.startswith('Acceptance terraform/install status: '))
        self.assertEqual(dict(execution=dict(result='Failed', reason='ExecutionFailed', sequence=1),
                              conditions=[dict(type='Ready', status='False', reason='ExecutionFailed')]),
                         json.loads(public.split(' status: ', 1)[1]))
        self.assertNotIn('SECRET_SENTINEL', public)
        self.assertIn('SECRET_SENTINEL', (self.root / 'release-evidence/private-terraform-install.log').read_text())
        self.assertIsNone(M.safe_failure_status(dict(execution=dict(sequence=True), conditions=[])))
        self.assertIsNone(M.safe_failure_status(dict(execution={}, conditions=[], message='SECRET_SENTINEL')))

    def test_cri_queries_put_flags_before_one_reference_and_keep_exact_config(self):
        lines = (ROOT / '.github/ci/accept-packaged-candidate.sh').read_text().splitlines()
        positions = [i for i, line in enumerate(lines) if 'crictl inspecti' in line]
        self.assertEqual(3, len(positions))
        controller = 'iacstack-controller:v0.5.0'
        runner = 'iacstack-runner-terraform:v0.5.0'
        published = 'ghcr.io/iacstack/iacstack-controller@sha256:' + 'd' * 64
        references = ['docker.io/library/' + controller, 'docker.io/library/' + runner, published]
        fake = r'''docker() {
          [[ "$1" == exec && "$2" == owned-node && "$3" == crictl && "$4" == inspecti ]] || return 65
          shift 4
          [[ "$#" == 3 && "$1" == -o && "$2" == json && "$3" == "$expected_ref" ]] || return 64
          printf '{"status":{"id":"%s"}}' "$observed_config"
        }
'''
        for case, position in enumerate(positions):
            snippet = lines[position]
            if 'image_proof=' in snippet:
                snippet += '\n' + lines[position + 1]
            for observed, succeeds in [('sha256:' + 'a' * 64, True), ('sha256:' + 'b' * 64, False)]:
                with self.subTest(case=case, matches=succeeds):
                    env = dict(os.environ, node='owned-node', controller=published if case == 2 else controller,
                        candidate_runner=runner, expected_ref=references[case], observed_config=observed,
                        controller_config='sha256:' + 'a' * 64, runner_config='sha256:' + 'a' * 64,
                        expected_config='sha256:' + 'a' * 64)
                    result = subprocess.run(['bash', '-c', fake + '\nprobe() {\n' + snippet + '\n}\nprobe'],
                        env=env, capture_output=True, text=True)
                    self.assertEqual(succeeds, result.returncode == 0, result.stderr)

    def test_only_sanitized_metadata_precedes_the_actual_release_guard(self):
        workflow = (ROOT / '.github/workflows/release-candidate.yml').read_text()
        modern = workflow.split('  verified_package:\n', 1)[1].split('  promote_verified:\n', 1)[0]
        metadata = modern.split('name: Share only review metadata', 1)[1].split('      - name:', 1)[0]
        self.assertIn('/release-evidence/approval-request.json', metadata)
        self.assertIn('/release-evidence/sanitized-checks.json', metadata)
        self.assertNotIn('path: ${{ runner.temp }}/release-candidate', metadata)
        self.assertNotIn('private-', metadata)
        guard = modern.index('control-plane/scripts/check-license.py --release')
        self.assertLess(guard, modern.index('name: Upload the approved candidate bundle'))
        self.assertLess(modern.index('release-one-run.py accept'), modern.index('release-source.py publish --source-only'))
        self.assertNotIn('continue-on-error', modern)
        package = (ROOT / '.github/ci/release-bundle.sh').read_text()
        legacy_verify = package.split('verify_kind() {', 1)[1].split('layout_digest() {', 1)[0]
        self.assertIn('[[ "$sha" == "$GITHUB_SHA" ]]', legacy_verify)
        self.assertNotIn('IACSTACK_PRODUCT_SHA', legacy_verify)


if __name__ == '__main__':
    unittest.main()
